from django.utils.dateparse import parse_datetime
from django.utils.timezone import is_naive

from api.safety import error_response
from api.utils import parse_json_body
from courses.models import Course
from courses.registration_course_reassignment import (
    UNSET,
    CourseReassignmentError,
    reassign_registration_course,
)

BODY_FIELDS = {
    "from_course",
    "to_course",
    "created_from",
    "created_before",
    "registration_ids",
    "reconcile_relay",
    "dry_run",
}


def _resolve_course_slug(raw, field_name):
    if raw is None:
        return None, None
    if not isinstance(raw, str) or not raw.strip():
        return None, error_response(
            f"{field_name} must be a course slug or null",
            "validation_error",
        )
    course = Course.objects.filter(slug=raw.strip()).first()
    if course is None:
        return None, error_response(
            f"Course not found: {raw.strip()}",
            "not_found",
            status=404,
        )
    return course, None


def _parse_iso_datetime(raw, field_name):
    if raw is None:
        return None, None
    if not isinstance(raw, str) or not raw.strip():
        return None, error_response(
            f"{field_name} must be an ISO 8601 datetime string",
            "validation_error",
        )
    parsed = parse_datetime(raw.strip())
    if parsed is None or is_naive(parsed):
        return None, error_response(
            f"{field_name} must be a timezone-aware ISO 8601 datetime",
            "validation_error",
        )
    return parsed, None


def _parse_registration_ids(raw):
    if raw is None:
        return None, None
    if not isinstance(raw, list) or not all(
        isinstance(item, int) and not isinstance(item, bool) for item in raw
    ):
        return None, error_response(
            "registration_ids must be a list of integers",
            "validation_error",
        )
    return raw, None


def reassign_registration_course_payload(campaign, request):
    data, err = parse_json_body(request)
    if err:
        return None, err
    if not isinstance(data, dict):
        return None, error_response("Body must be an object", "invalid_body")
    unknown = set(data) - BODY_FIELDS
    if unknown:
        return None, error_response(
            f"Unknown field: {sorted(unknown)[0]}",
            "validation_error",
        )
    if "to_course" not in data:
        return None, error_response(
            "to_course is required (course slug or null for waitlist)",
            "validation_error",
        )

    to_course, err = _resolve_course_slug(data["to_course"], "to_course")
    if err:
        return None, err

    from_course = UNSET
    if "from_course" in data:
        from_course, err = _resolve_course_slug(
            data["from_course"], "from_course"
        )
        if err:
            return None, err

    created_from, err = _parse_iso_datetime(
        data.get("created_from"), "created_from"
    )
    if err:
        return None, err

    created_before, err = _parse_iso_datetime(
        data.get("created_before"), "created_before"
    )
    if err:
        return None, err

    registration_ids, err = _parse_registration_ids(
        data.get("registration_ids")
    )
    if err:
        return None, err

    try:
        result = reassign_registration_course(
            campaign,
            to_course,
            from_course=from_course,
            created_from=created_from,
            created_before=created_before,
            registration_ids=registration_ids,
            apply=not bool(data.get("dry_run", True)),
            reconcile_relay=bool(data.get("reconcile_relay", True)),
        )
    except CourseReassignmentError as exc:
        return None, error_response(exc.message, exc.code, status=exc.status)

    payload = {
        "applied": result.applied,
        "campaign": result.campaign_slug,
        "from_course": result.from_course_slug,
        "to_course": result.to_course_slug,
        "campaign_total": result.campaign_total,
        "matched_count": result.matched_count,
        "eligible_count": result.eligible_count,
        "reassigned_count": result.reassigned_count,
        "retained_count": result.retained_count,
        "target_count_before": result.target_count_before,
        "target_count_after": result.target_count_after,
        "relay_removed_count": result.relay_removed_count,
        "relay_upserted_count": result.relay_upserted_count,
        "relay_skipped_count": result.relay_skipped_count,
        "relay_events_queued": result.relay_events_queued,
        "emails_queued": result.emails_queued,
    }
    return payload, None
