"""In-place reassignment of CourseRegistration course/waitlist targets.

Writes bypass ``CourseRegistration.save`` (queryset ``update``) so no
application notification is queued, no approval side effects replay, and
registration identity, consent flags, email confirmation, and learner
enrollment/submission history remain untouched.

Only eligible registrations' Relay list memberships are reconciled (removed
from old list, bulk-upserted into new list) without touching contact
subscription/suppression status and without sending mail.
"""

from collections import OrderedDict
import copy
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from uuid import uuid4

from django.db import transaction

from course_management.datamailer.client import DatamailerConfig
from course_management.datamailer.keys import datamailer_ordering_key
from course_management.datamailer.payloads.base import (
    removed_recipient_list_member_payload,
)
from course_management.datamailer.payloads.registration_members import (
    approved_registration_recipient_list_payload,
    registration_recipient_list_payload,
)
from course_management.datamailer.recipient_list_batches import (
    add_member_to_batches,
)
from course_management.datamailer.sync.bulk import (
    RecipientListBulkUpsertData,
    enqueue_recipient_list_bulk_upsert,
)
from course_management.datamailer_outbox import (
    DatamailerOutboxEventData,
    enqueue_datamailer_outbox_events,
)
from courses.models import Course, CourseRegistration

UNSET = object()


class CourseReassignmentError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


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


def _reconcile_reassigned_relay(
    campaign_slug: str,
    old_snapshots: list[CourseRegistration],
    new_snapshots: list[CourseRegistration],
) -> None:
    """Remove old list memberships and bulk-upsert new ones for moved rows."""
    config = DatamailerConfig.from_settings()
    if config is None:
        return

    run_id = uuid4().hex[:12]

    remove_events = []
    for old_reg in old_snapshots:
        list_payloads = [registration_recipient_list_payload(old_reg)]
        if old_reg.status == CourseRegistration.Status.APPROVED:
            list_payloads.append(
                approved_registration_recipient_list_payload(
                    old_reg, force=True
                )
            )
        ordering_key = datamailer_ordering_key(old_reg)
        for lp in list_payloads:
            if lp is None:
                continue
            member_payload = removed_recipient_list_member_payload(lp.payload)
            remove_events.append(
                DatamailerOutboxEventData(
                    event_type="recipient_list.member_remove",
                    idempotency_key=(
                        "recipient-list.member-remove:reassign:"
                        f"{run_id}:{lp.list_key}:{lp.source_object_key}"
                    ),
                    ordering_key=ordering_key,
                    payload={
                        "list_key": lp.list_key,
                        "source_object_key": lp.source_object_key,
                        "member_payload": member_payload,
                        "label": "registration_reassign",
                        "object_id": old_reg.pk,
                    },
                    dispatch_immediately=False,
                )
            )

    if remove_events:
        enqueue_datamailer_outbox_events(remove_events)

    batches: OrderedDict = OrderedDict()
    for new_reg in new_snapshots:
        item = registration_recipient_list_payload(new_reg)
        if item is not None:
            add_member_to_batches(batches, item)
        if new_reg.status == CourseRegistration.Status.APPROVED:
            approved_item = approved_registration_recipient_list_payload(
                new_reg
            )
            if approved_item is not None:
                add_member_to_batches(batches, approved_item)

    for list_key, batch_payload in batches.items():
        enqueue_recipient_list_bulk_upsert(
            RecipientListBulkUpsertData(
                config=config,
                list_key=list_key,
                payload=batch_payload,
                idempotency_key=f"reassign:{run_id}:{list_key}",
                ordering_key=f"campaign:{campaign_slug}",
            )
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

        reassigned_count = (
            CourseRegistration.objects.filter(pk__in=eligible_ids).update(
                course=to_course
            )
            if eligible_ids
            else 0
        )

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

        relay_removed_count = 0
        relay_upserted_count = 0
        if reconcile_relay and old_snapshots:
            relay_removed_count = len(old_snapshots)
            relay_upserted_count = len(new_snapshots)
            transaction.on_commit(
                partial(
                    _reconcile_reassigned_relay,
                    campaign.slug,
                    old_snapshots,
                    new_snapshots,
                )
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
        relay_removed_count=relay_removed_count,
        relay_upserted_count=relay_upserted_count,
        emails_queued=0,
    )
