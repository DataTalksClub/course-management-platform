"""In-place reassignment of CourseRegistration course/waitlist targets.

Writes bypass ``CourseRegistration.save`` (queryset ``update``) so no
application notification is queued, no approval side effects replay, and
registration identity, consent flags, email confirmation, and learner
enrollment/submission history remain untouched.

All applicable Relay outbox operations are persisted in the same database
transaction as the registration update with deferred dispatch (never
synchronous HTTP in request/transaction scope). Opted-out, suppressed, or
non-consenting registrations are still removed from the old cohort's list
when moved, and are skipped from target waitlist/cohort mailing-list upserts
without touching contact subscription/suppression status and without sending
mail.
"""

from collections import OrderedDict
import copy
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from django.db import transaction

from course_management.datamailer.client import DatamailerConfig
from course_management.datamailer.client_chunking import (
    chunk_payload_by_members,
)
from course_management.datamailer.client_recipient_lists import (
    BULK_REMOVE_MAX_KEYS,
)
from course_management.datamailer.payloads.registration_common import (
    registration_email,
)
from course_management.datamailer.payloads.registration_members import (
    approved_registration_recipient_list_payload,
    registration_recipient_list_payload,
)
from course_management.datamailer.payloads.send import (
    recipient_list_member_sync_payload,
)
from course_management.datamailer.recipient_list_batches import (
    add_member_to_batches,
)
from course_management.datamailer_outbox import (
    DatamailerOutboxEventData,
    REASSIGNMENT_ORDERING_KEY_PREFIX,
    enqueue_datamailer_outbox_events,
)
from courses.models import Course, CourseRegistration
from data.models import DatamailerContactEvent

UNSET = object()
DB_UPDATE_BATCH_SIZE = 500
MAX_BULK_UPSERT_MEMBERS = 100
SUPPRESSION_EVENT_TYPES = (
    "contact.hard_bounced",
    "contact.complained",
)
SUBSCRIPTION_EVENT_TYPES = (
    "subscription.unsubscribed",
    "subscription.resubscribed",
)
CONSENT_EVENT_TYPES = SUPPRESSION_EVENT_TYPES + SUBSCRIPTION_EVENT_TYPES
WAITLIST_PREFERENCE_KEYS = ("", "email_course_updates")


class CourseReassignmentError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class _RelayReconcileCounts:
    removed_count: int = 0
    upserted_count: int = 0
    skipped_count: int = 0
    events_queued: int = 0


@dataclass(frozen=True)
class CourseReassignmentResult:
    applied: bool
    campaign_slug: str
    from_course_slug: str | None
    to_course_slug: str | None
    campaign_total: int
    matched_count: int
    eligible_count: int
    reassigned_count: int
    retained_count: int
    target_count_before: int
    target_count_after: int
    relay_removed_count: int
    relay_upserted_count: int
    relay_skipped_count: int = 0
    relay_events_queued: int = 0
    emails_queued: int = 0


def _filtered_queryset(
    campaign,
    *,
    from_course=UNSET,
    created_from: datetime | None = None,
    created_before: datetime | None = None,
    registration_ids: list[int] | None = None,
):
    qs = CourseRegistration.objects.filter(campaign=campaign)
    if from_course is not UNSET:
        qs = qs.filter(course=from_course)
    if created_from is not None:
        qs = qs.filter(created_at__gte=created_from)
    if created_before is not None:
        qs = qs.filter(created_at__lt=created_before)
    if registration_ids is not None:
        qs = qs.filter(pk__in=registration_ids)
    return qs


def _exclude_already_in_target(qs, to_course: Course | None):
    if to_course is None:
        return qs.exclude(course__isnull=True)
    return qs.exclude(course=to_course)


def _opted_out_or_suppressed_emails(emails: set[str]) -> set[str]:
    """Return normalized emails suppressed or opted out in Relay callbacks."""
    if not emails:
        return set()

    sorted_emails = sorted(emails)
    blocked: set[str] = set()
    sub_events_by_email: dict[str, list[dict]] = {}

    for start in range(0, len(sorted_emails), DB_UPDATE_BATCH_SIZE):
        batch = sorted_emails[start : start + DB_UPDATE_BATCH_SIZE]
        rows = DatamailerContactEvent.objects.filter(
            email__in=batch,
            event_type__in=CONSENT_EVENT_TYPES,
        ).values(
            "id",
            "email",
            "event_type",
            "preference_key",
            "occurred_at",
            "created_at",
        )
        for row in rows:
            email = (row["email"] or "").strip().lower()
            if not email:
                continue
            if row["event_type"] in SUPPRESSION_EVENT_TYPES:
                blocked.add(email)
            elif row["preference_key"] in WAITLIST_PREFERENCE_KEYS:
                sub_events_by_email.setdefault(email, []).append(row)

    for email, events in sub_events_by_email.items():
        if email in blocked:
            continue
        events.sort(
            key=lambda e: (e["occurred_at"] or e["created_at"], e["id"])
        )
        global_unsubscribed = False
        course_updates_unsubscribed = False
        for event in events:
            is_unsub = event["event_type"] == "subscription.unsubscribed"
            if event["preference_key"] == "":
                global_unsubscribed = is_unsub
            elif event["preference_key"] == "email_course_updates":
                course_updates_unsubscribed = is_unsub
        if global_unsubscribed or course_updates_unsubscribed:
            blocked.add(email)

    return blocked


def _is_eligible_for_target_list_upsert(
    registration: CourseRegistration,
    blocked_emails: set[str],
) -> bool:
    if not registration.accepted_newsletter:
        return False
    email = registration_email(registration)
    if not email or email in blocked_emails:
        return False
    return True


def _chunk_bulk_upsert_payload(member_sync_payload: dict) -> list[dict]:
    members = member_sync_payload.get("members") or []
    if not members:
        return []
    chunks: list[dict] = []
    for start in range(0, len(members), MAX_BULK_UPSERT_MEMBERS):
        sliced = {
            **member_sync_payload,
            "members": members[start : start + MAX_BULK_UPSERT_MEMBERS],
        }
        chunks.extend(chunk_payload_by_members(sliced))
    return chunks


def _reconcile_reassigned_relay(
    campaign_slug: str,
    old_snapshots: list[CourseRegistration],
    new_snapshots: list[CourseRegistration],
) -> _RelayReconcileCounts:
    """Persist deferred outbox events for old removals and eligible upserts."""
    config = DatamailerConfig.from_settings()
    if config is None:
        return _RelayReconcileCounts()

    run_id = uuid4().hex
    ordering_key = f"{REASSIGNMENT_ORDERING_KEY_PREFIX}{campaign_slug}"

    removals_by_list: dict[str, list[str]] = {}
    for old_reg in old_snapshots:
        list_payloads = [registration_recipient_list_payload(old_reg)]
        if old_reg.status == CourseRegistration.Status.APPROVED:
            list_payloads.append(
                approved_registration_recipient_list_payload(
                    old_reg, force=True
                )
            )
        for item in list_payloads:
            if item is not None:
                removals_by_list.setdefault(item.list_key, []).append(
                    item.source_object_key
                )

    remove_events: list[DatamailerOutboxEventData] = []
    for list_key, source_object_keys in removals_by_list.items():
        for start in range(0, len(source_object_keys), BULK_REMOVE_MAX_KEYS):
            chunk_index = start // BULK_REMOVE_MAX_KEYS + 1
            remove_events.append(
                DatamailerOutboxEventData(
                    event_type="recipient_list.members_bulk_remove",
                    idempotency_key=(
                        "recipient-list.members-bulk-remove:"
                        f"reassign:{run_id}:{list_key}:{chunk_index}"
                    ),
                    ordering_key=ordering_key,
                    payload={
                        "list_key": list_key,
                        "source_object_keys": source_object_keys[
                            start : start + BULK_REMOVE_MAX_KEYS
                        ],
                    },
                    dispatch_immediately=False,
                )
            )

    candidate_emails = {
        email
        for new_reg in new_snapshots
        if (email := registration_email(new_reg))
    }
    blocked_emails = _opted_out_or_suppressed_emails(candidate_emails)

    batches: OrderedDict = OrderedDict()
    upserted_members = 0
    skipped_registrations = 0
    for new_reg in new_snapshots:
        if not _is_eligible_for_target_list_upsert(new_reg, blocked_emails):
            skipped_registrations += 1
            continue
        item = registration_recipient_list_payload(new_reg)
        if item is not None:
            add_member_to_batches(batches, item)
            upserted_members += 1
        if new_reg.status == CourseRegistration.Status.APPROVED:
            approved_item = approved_registration_recipient_list_payload(
                new_reg
            )
            if approved_item is not None:
                add_member_to_batches(batches, approved_item)
                upserted_members += 1

    bulk_upsert_events: list[DatamailerOutboxEventData] = []
    for list_key, batch_payload in batches.items():
        member_sync_payload = recipient_list_member_sync_payload(
            config,
            batch_payload,
        )
        for chunk_idx, chunk_payload in enumerate(
            _chunk_bulk_upsert_payload(member_sync_payload),
            start=1,
        ):
            bulk_upsert_events.append(
                DatamailerOutboxEventData(
                    event_type="recipient_list.members_bulk_upsert",
                    idempotency_key=(
                        "recipient-list.members-bulk-upsert:"
                        f"reassign:{run_id}:{list_key}:{chunk_idx}"
                    ),
                    ordering_key=ordering_key,
                    payload={
                        "list_key": list_key,
                        "member_sync_payload": chunk_payload,
                    },
                    dispatch_immediately=False,
                )
            )

    all_events = [*remove_events, *bulk_upsert_events]
    enqueued = (
        enqueue_datamailer_outbox_events(all_events) if all_events else []
    )
    return _RelayReconcileCounts(
        removed_count=sum(len(keys) for keys in removals_by_list.values()),
        upserted_count=upserted_members,
        skipped_count=skipped_registrations,
        events_queued=len(enqueued),
    )


def reassign_registration_course(
    campaign,
    to_course: Course | None,
    *,
    from_course=UNSET,
    created_from: datetime | None = None,
    created_before: datetime | None = None,
    registration_ids: list[int] | None = None,
    apply: bool = False,
    reconcile_relay: bool = True,
) -> CourseReassignmentResult:
    if from_course is not UNSET:
        same_none = from_course is None and to_course is None
        same_course = (
            from_course is not None
            and to_course is not None
            and from_course.pk == to_course.pk
        )
        if same_none or same_course:
            raise CourseReassignmentError(
                "unchanged",
                "Source and target courses are the same",
                status=409,
            )

    if (
        created_from is not None
        and created_before is not None
        and created_from >= created_before
    ):
        raise CourseReassignmentError(
            "invalid_range",
            "created_from must be before created_before",
            status=400,
        )

    from_slug = (
        None
        if from_course is UNSET or from_course is None
        else from_course.slug
    )
    to_slug = None if to_course is None else to_course.slug

    campaign_qs = CourseRegistration.objects.filter(campaign=campaign)
    campaign_total = campaign_qs.count()
    target_count_before = campaign_qs.filter(course=to_course).count()

    matched_qs = _filtered_queryset(
        campaign,
        from_course=from_course,
        created_from=created_from,
        created_before=created_before,
        registration_ids=registration_ids,
    )
    eligible_qs = _exclude_already_in_target(matched_qs, to_course)

    if not apply:
        matched_count = matched_qs.count()
        eligible_count = eligible_qs.count()
        if from_course is not UNSET:
            source_total = campaign_qs.filter(course=from_course).count()
            retained_count = source_total - eligible_count
        else:
            retained_count = campaign_total - eligible_count
        return CourseReassignmentResult(
            applied=False,
            campaign_slug=campaign.slug,
            from_course_slug=from_slug,
            to_course_slug=to_slug,
            campaign_total=campaign_total,
            matched_count=matched_count,
            eligible_count=eligible_count,
            reassigned_count=0,
            retained_count=retained_count,
            target_count_before=target_count_before,
            target_count_after=target_count_before,
            relay_removed_count=0,
            relay_upserted_count=0,
            relay_skipped_count=0,
            relay_events_queued=0,
            emails_queued=0,
        )

    with transaction.atomic():
        locked_rows = list(
            eligible_qs.select_for_update(of=("self",))
            .select_related("campaign", "course", "user")
            .order_by("pk")
        )
        matched_count = matched_qs.count()
        eligible_count = len(locked_rows)
        old_snapshots = [copy.copy(reg) for reg in locked_rows]
        eligible_ids = [reg.pk for reg in old_snapshots]

        reassigned_count = 0
        for start in range(0, len(eligible_ids), DB_UPDATE_BATCH_SIZE):
            batch_ids = eligible_ids[start : start + DB_UPDATE_BATCH_SIZE]
            reassigned_count += CourseRegistration.objects.filter(
                pk__in=batch_ids
            ).update(course=to_course)

        new_snapshots = []
        to_course_id = to_course.pk if to_course is not None else None
        for reg in old_snapshots:
            updated = copy.copy(reg)
            updated.course = to_course
            updated.course_id = to_course_id
            new_snapshots.append(updated)

        target_count_after = campaign_qs.filter(course=to_course).count()
        if from_course is not UNSET:
            retained_count = campaign_qs.filter(course=from_course).count()
        else:
            retained_count = campaign_total - reassigned_count

        relay_counts = _RelayReconcileCounts()
        if reconcile_relay and old_snapshots:
            relay_counts = _reconcile_reassigned_relay(
                campaign.slug,
                old_snapshots,
                new_snapshots,
            )

    return CourseReassignmentResult(
        applied=True,
        campaign_slug=campaign.slug,
        from_course_slug=from_slug,
        to_course_slug=to_slug,
        campaign_total=campaign_total,
        matched_count=matched_count,
        eligible_count=eligible_count,
        reassigned_count=reassigned_count,
        retained_count=retained_count,
        target_count_before=target_count_before,
        target_count_after=target_count_after,
        relay_removed_count=relay_counts.removed_count,
        relay_upserted_count=relay_counts.upserted_count,
        relay_skipped_count=relay_counts.skipped_count,
        relay_events_queued=relay_counts.events_queued,
        emails_queued=0,
    )
