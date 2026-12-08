"""Application lifecycle notifications through the Relay transactional API."""

import logging
from datetime import timedelta
from urllib.parse import urlparse

import requests
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Max, Q
from django.urls import reverse
from django.utils.formats import date_format
from django.utils import timezone

from course_management.observability import record_event
from course_management.relay.message_format import (
    custom_message_html,
    custom_message_text,
)
from course_management.relay.retry_policy import is_permanent_relay_error
from course_management.worker_lock import worker_lock
from courses.models.application_notification import ApplicationNotification

logger = logging.getLogger(__name__)
DEFAULT_OPERATOR = "alexey@datatalks.club"
RETRYABLE_BACKOFF = timedelta(minutes=5)
PERMANENT_BACKOFF = timedelta(hours=24)


class RelaySuppressionRejected(Exception):
    """The relay will not deliver to this recipient: their contact state
    (hard bounce, unsubscribe, category opt-out) makes the send permanently
    not allowed. Every retry replays the same stored decision, so dispatch
    parks the notification terminal instead of backing off forever."""

    def __init__(self, reason=""):
        self.reason = str(reason or "suppressed")[:100]
        super().__init__(f"relay_suppressed:{self.reason}")


def operator_recipients():
    configured = getattr(settings, "APPLICATION_NOTIFICATION_OPERATORS", [])
    if isinstance(configured, str):
        configured = configured.split(",")
    recipients = {DEFAULT_OPERATOR}
    for raw in configured:
        email = raw.strip().lower()
        if email:
            validate_email(email)
            recipients.add(email)
    return sorted(recipients)


def notification_context(registration, custom_message=""):
    from django.contrib.sites.models import Site

    domain = Site.objects.get_current().domain
    base = getattr(settings, "SITE_URL", "") or f"https://{domain}"
    base = base.rstrip("/")
    course = registration.course or registration.campaign.current_course
    registration_path = reverse(
        "registration_campaign",
        kwargs={"campaign_slug": registration.campaign.slug},
    )
    course_url = base + (
        reverse("course", kwargs={"course_slug": course.slug})
        if course
        else registration_path
    )
    github_url = ""
    if course is not None:
        github_url = (course.github_repo_url or "").strip()
    message_text = (custom_message or "").strip()
    if registration.status == "approved":
        if course is None:
            raise ValueError(
                "accepted registration has no course for student information"
            )
        course_information = _accepted_course_information(course)
        message_text = "\n\n".join(
            part for part in (course_information, message_text) if part
        )
    return {
        "name": (registration.name or "").strip() or "Applicant",
        "applicant_email": registration.email_normalized,
        "campaign_title": registration.campaign.title,
        "course_title": course.title if course else registration.campaign.title,
        "course_url": course_url,
        "custom_message": message_text,
        "custom_message_html": custom_message_html(message_text),
        "custom_message_text": custom_message_text(message_text),
        "invite_url": (
            base + registration_path + f"?ref={registration.pk}"
        ),
        "github_url": github_url,
        "review_url": base + reverse(
            "cadmin_campaign_registrations",
            kwargs={"campaign_slug": registration.campaign.slug},
        ) + "?status=pending",
    }


def _accepted_course_information(course):
    """Build the course-specific logistics included with every acceptance."""
    sections = []
    if course.start_date:
        start = date_format(course.start_date, "D j M Y")
        # Late acceptances must not read as if the course were still ahead.
        if course.start_date > timezone.localdate():
            sections.append(f"Course starts: {start}.")
        else:
            sections.append(f"The course has already started ({start}).")

    schedule_details = (course.live_session_schedule_details or "").strip()
    schedule_url = (course.live_session_schedule_url or "").strip()
    if schedule_details or schedule_url:
        schedule = schedule_details or "Live sessions and Q&A."
        if schedule_url:
            schedule += f" [Open the schedule and join details]({schedule_url})."
        sections.append(schedule)

    github_url = (course.github_repo_url or "").strip()
    if github_url:
        sections.append(
            "All course content is on GitHub: "
            f"[open the course repository]({github_url})."
        )

    sections.append(
        "The platform course page is only for logistics: homework, "
        "submissions, projects, and leaderboard."
    )

    support_channel_url = (course.support_channel_url or "").strip()
    support_channel_name = (course.support_channel_name or "").strip()
    if support_channel_url:
        support_channel_name = (
            support_channel_name or "the course help channel"
        )
        sections.append(
            "Questions? Ask in "
            f"[{support_channel_name}]({support_channel_url})."
        )

    support_email = (course.support_email or "").strip()
    if support_email:
        sections.append(f"Questions? Email {support_email}.")

    return "\n\n".join(sections)


def queue_application_notifications(
    registration, previous_status, custom_message=""
):
    created = previous_status is None
    if created and registration.status not in {"approved", "rejected"}:
        # Per-registration operator emails are disabled: operators receive
        # one daily registration digest instead (see registration_digest).
        # Registrant-facing decision mail below is unchanged.
        return
    elif registration.status != previous_status and registration.status in {
        "approved", "rejected",
    }:
        template = f"application-{registration.status}"
        recipients = [registration.email_normalized]
        latest = registration.application_notifications.aggregate(
            sequence=Max("decision_sequence"),
        )["sequence"] or 0
        sequence = latest + 1
    else:
        return
    context = notification_context(
        registration, custom_message=custom_message
    )
    for recipient in recipients:
        ApplicationNotification.objects.get_or_create(
            registration=registration,
            decision_sequence=sequence,
            recipient=recipient,
            defaults={"template_key": template, "context": context},
        )


def relay_request(method, path, payload):
    base = getattr(settings, "RELAY_URL", "").rstrip("/")
    parsed = urlparse(base)
    if not (
        parsed.scheme in {"http", "https"} and parsed.netloc
        and getattr(settings, "RELAY_API_KEY", "")
        and getattr(settings, "RELAY_CLIENT", "")
    ):
        raise ValueError("relay_config_missing_or_invalid")
    response = requests.request(
        method, base + path,
        headers={"Authorization": f"Bearer {settings.RELAY_API_KEY}"},
        json=payload,
        timeout=getattr(settings, "RELAY_TIMEOUT_SECONDS", 60),
    )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict):
        raise ValueError("relay_invalid_response")
    return result


def skipped_rejection_message(exc):
    """The relay's skipped message from a TransactionalSendRejected 409
    body, or None when the error is some other relay rejection."""
    response = getattr(exc, "response", None)
    if getattr(response, "status_code", None) != 409:
        return None
    try:
        payload = response.json()
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    message = payload.get("message")
    if isinstance(message, dict) and message.get("status") == "skipped":
        return message
    return None


def send_transactional_message(
    template_key, recipient, context, idempotency_key,
    source="cmp-application-notifications",
):
    payload = {
        "client": settings.RELAY_CLIENT,
        "audience": settings.RELAY_AUDIENCE,
        "email": recipient,
        "template_key": template_key,
        "category_tag": "transactional",
        "idempotency_key": idempotency_key,
        "context": context,
        "metadata": {"source": source},
    }
    if getattr(settings, "RELAY_FROM_EMAIL", ""):
        payload["from_email"] = settings.RELAY_FROM_EMAIL
    if getattr(settings, "RELAY_TRANSACTIONAL_DRY_RUN", False):
        payload["dry_run"] = True
    try:
        result = relay_request("POST", "/api/transactional/send", payload)
    except requests.HTTPError as exc:
        # The relay rejects a send it skipped at acceptance time with 409
        # and the skipped message in the body. That is the same terminal
        # contact-side decision a 202 replay reports; surface it as such.
        message = skipped_rejection_message(exc)
        if message is not None:
            raise RelaySuppressionRejected(message.get("last_error")) from exc
        raise
    message = result.get("message") or {}
    if not isinstance(message, dict):
        raise ValueError("relay_invalid_message")
    if message.get("status") == "skipped":
        # Terminal: the relay stored its refusal (hard bounce, unsubscribe)
        # and replays it for every retry.
        raise RelaySuppressionRejected(message.get("last_error"))
    if message.get("status") in {"failed", "cancelled"}:
        raise ValueError("relay_message_not_accepted")
    dry_run_accepted = payload.get("dry_run") and result.get("would_deliver") is True
    if not message.get("id") and not dry_run_accepted:
        raise ValueError("relay_acknowledgement_missing")
    return str(message.get("id") or "")


def send_notification(notification):
    return send_transactional_message(
        notification.template_key,
        notification.recipient,
        notification.context,
        f"cmp-application:{notification.idempotency_key}",
    )


def process_application_notifications(limit=100):
    now = timezone.now()
    lease_expired = now - timedelta(minutes=5)
    eligible = Q(
        status__in=["pending", "failed"], next_attempt_at__lte=now,
    ) | Q(status="processing", last_attempt_at__lt=lease_expired)
    ids = list(ApplicationNotification.objects.filter(eligible).order_by(
        "created_at", "pk",
    ).values_list("pk", flat=True)[:limit])
    for pk in ids:
        with worker_lock(f"application-notification:{pk}") as acquired:
            if acquired:
                dispatch_notification(pk, now, lease_expired)
    return len(ids)


def dispatch_notification(pk, now, lease_expired):
    with transaction.atomic():
        notification = ApplicationNotification.objects.select_for_update().get(pk=pk)
        if notification.status == "sent" or (
            notification.status == "processing"
            and notification.last_attempt_at
            and notification.last_attempt_at >= lease_expired
        ) or notification.next_attempt_at > now:
            return
        notification.status = "processing"
        notification.attempt_count += 1
        notification.last_attempt_at = now
        notification.save()
    try:
        message_id = send_notification(notification)
    except RelaySuppressionRejected as exc:
        # Terminal: the recipient's contact state (hard bounce, unsubscribe)
        # makes delivery permanently not allowed, so no retry can succeed.
        # The applicant still needs reaching (e.g. a corrected address) —
        # approved_registrations_without_sent_notification (the staff
        # reconciliation worklist) keeps counting them; the retry loop and
        # worker alarms stop (check_cmp_workers reports them as info).
        error = str(exc)[:100]
        logger.info("Relay application notification suppressed id=%s error=%s", pk, error)
        ApplicationNotification.objects.filter(pk=pk).update(
            status="skipped", last_error=error,
            updated_at=timezone.now(),
        )
        record_event("datamailer.health_warning", properties={
            "source": "application-notifications", "notification_id": pk,
            "status": "suppressed", "error": error,
        })
    except Exception as exc:
        # Never persist response bodies, credentials or recipient data in
        # logs/alerts. The failed row retains the identity for safe retry.
        # Permanent Relay 4xx (e.g. unknown template_key) backs off 24h to
        # avoid hot retry loops; transient or unexpected errors retry in 5min.
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        error = (f"HTTP {status_code}" if status_code else type(exc).__name__)[:100]
        logger.error("Relay application notification failed id=%s error=%s", pk, error)
        if (
            isinstance(exc, (requests.RequestException, ValueError, ValidationError))
            and is_permanent_relay_error(exc)
        ):
            delay = PERMANENT_BACKOFF
        else:
            delay = RETRYABLE_BACKOFF
        ApplicationNotification.objects.filter(pk=pk).update(
            status="failed", last_error=error,
            next_attempt_at=timezone.now() + delay,
            updated_at=timezone.now(),
        )
        record_event("datamailer.health_warning", properties={
            "source": "application-notifications", "notification_id": pk,
            "status": "failed", "error": error,
        })
    else:
        ApplicationNotification.objects.filter(pk=pk).update(
            status="sent", relay_message_id=message_id, last_error="",
            updated_at=timezone.now(),
        )


def approved_registrations_without_sent_notification(
    now=None, grace_minutes=10, campaign_slug=None
):
    """Return approved registrations missing a sent application-approved row."""
    from django.db.models import Exists, OuterRef
    from courses.models.course import CourseRegistration

    sent_approval = ApplicationNotification.objects.filter(
        registration=OuterRef("pk"),
        template_key="application-approved",
        status=ApplicationNotification.Status.SENT,
    )
    qs = CourseRegistration.objects.filter(
        status=CourseRegistration.Status.APPROVED,
    ).annotate(
        has_sent_approval=Exists(sent_approval),
    ).filter(has_sent_approval=False)
    if campaign_slug:
        qs = qs.filter(campaign__slug=campaign_slug)
    if grace_minutes:
        cutoff = (now or timezone.now()) - timedelta(minutes=grace_minutes)
        qs = qs.filter(updated_at__lt=cutoff)
    return qs


# The retired silent genmedia bulk approval (removed 2026-11-04, cdfe0e1)
# stamped auto_approved_at just before writing its GenmediaApprovalRun row.
RETIRED_SILENT_RUN_WINDOW = timedelta(minutes=10)


def approved_without_send_classification(now=None, grace_minutes=10):
    """Split approved-without-sent registrations for the worker alarm.

    ``actionable`` is what the watchdog alarms on: an approval CMP should
    deliver but has not. Two verified terminal classes are reported as
    counts only (they remain in the reconciliation API worklist):

    - ``suppressed``: Relay refused delivery for the recipient's contact
      state (terminal SKIPPED); no CMP retry or replay can deliver it.
    - ``retired_silent``: approved without any notification row by the
      retired silent genmedia bulk run, which by design queued no email.
      Its writer is gone, so no new rows can enter this class.

    Neither class can clear without a learner send or record change, which
    need the course owner's decision; alarming on them hid real outages.
    """
    from django.db.models import Exists, OuterRef
    from courses.models import GenmediaApprovalRun

    gaps = approved_registrations_without_sent_notification(
        now=now, grace_minutes=grace_minutes
    )
    approval_rows = ApplicationNotification.objects.filter(
        registration=OuterRef("pk"), template_key="application-approved",
    )
    gaps = gaps.annotate(
        has_approval_row=Exists(approval_rows),
        has_suppressed_row=Exists(approval_rows.filter(
            status=ApplicationNotification.Status.SKIPPED,
        )),
    )
    silent_window = Q(pk__in=[])
    for run_created_at in GenmediaApprovalRun.objects.values_list(
        "created_at", flat=True
    ):
        silent_window |= Q(
            auto_approved_at__gte=run_created_at - RETIRED_SILENT_RUN_WINDOW,
            auto_approved_at__lte=run_created_at,
        )
    suppressed = Q(has_suppressed_row=True)
    retired_silent = Q(has_approval_row=False) & silent_window
    return {
        "actionable": gaps.exclude(suppressed).exclude(retired_silent),
        "suppressed": gaps.filter(suppressed),
        "retired_silent": gaps.exclude(suppressed).filter(retired_silent),
    }
