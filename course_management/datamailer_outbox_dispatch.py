import logging
from datetime import timedelta

import requests
from django.db import transaction
from django.utils import timezone

from course_management.worker_lock import worker_lock

from course_management.observability import record_event
from course_management.datamailer_outbox import (
    REASSIGNMENT_ORDERING_KEY_PREFIX,
    RETRYABLE_STATUSES,
    reassignment_outbox_predecessors,
)
from course_management.datamailer_outbox_senders import send_event
from course_management.datamailer_outbox_retry import (
    retry_delay,
    status_for_error,
)
from data.models import (
    DatamailerOutboxEvent,
    DatamailerOutboxStatus,
)


logger = logging.getLogger(__name__)


def dispatch_datamailer_outbox_event(event: DatamailerOutboxEvent) -> None:
    with worker_lock(f"outbox:{event.pk}") as acquired:
        if not acquired:
            return
        config = outbox_datamailer_config(event)
        if config is None:
            return
        if not claim_outbox_event(event):
            return
        dispatch_claimed_outbox_event(event, config)


def outbox_datamailer_config(event):
    from course_management.datamailer.client import DatamailerConfig

    config = DatamailerConfig.from_settings()
    if config is None:
        mark_failed(event, "Datamailer is not configured")
    return config


def claim_outbox_event(event):
    with transaction.atomic():
        locked = DatamailerOutboxEvent.objects.select_for_update().get(
            id=event.id
        )
        now = timezone.now()
        abandoned = (
            locked.status == DatamailerOutboxStatus.PROCESSING
            and (locked.last_attempt_at is None
                 or locked.last_attempt_at <= now - timedelta(seconds=240))
        )
        if not abandoned and (
            locked.status not in RETRYABLE_STATUSES
            or locked.next_attempt_at > now
        ):
            return False
        # A retrying or failed predecessor must acknowledge before a move's
        # additions or a later move in the same campaign can overtake it.
        if locked.ordering_key.startswith(REASSIGNMENT_ORDERING_KEY_PREFIX):
            if reassignment_outbox_predecessors(
                locked.pk, locked.ordering_key
            ).exists():
                return False
        mark_processing(locked)
        return True


def mark_processing(event):
    now = timezone.now()
    event.status = DatamailerOutboxStatus.PROCESSING
    event.attempt_count += 1
    event.last_attempt_at = now
    event.save(
        update_fields=[
            "status",
            "attempt_count",
            "last_attempt_at",
            "updated_at",
        ]
    )


def dispatch_claimed_outbox_event(event, config):
    from course_management.datamailer.client import DatamailerClient
    from course_management.datamailer.client_pacing import DatabaseRelayPacer

    client = DatamailerClient(
        config,
        pacer=DatabaseRelayPacer(),
        max_retries=0,
    )
    try:
        response = send_event(client, event.event_type, event.payload)
    except requests.RequestException as exc:
        if handle_outbox_send_error(event, config, exc):
            raise
        return

    mark_acked(event, response or {})


def handle_outbox_send_error(event, config, exc):
    logger.exception(
        "Datamailer outbox dispatch failed for event_id=%s",
        event.event_id,
    )
    mark_retry_or_failed(event, exc)
    return config.strict


def mark_acked(event, response_payload):
    now = timezone.now()
    response_data = json_response_payload(response_payload)
    DatamailerOutboxEvent.objects.filter(id=event.id).update(
        status=DatamailerOutboxStatus.ACKED,
        acked_at=now,
        next_attempt_at=now,
        last_error="",
        response_payload=response_data,
        updated_at=now,
    )
    record_event(
        "datamailer.outbox_acked",
        properties={
            "event_id": event.event_id,
            "event_type": event.event_type,
            "outbox_event_id": event.id,
        },
    )


def mark_retry_or_failed(event, exc):
    event.refresh_from_db()
    status = status_for_error(exc, event)
    now = timezone.now()
    last_error = str(exc)
    updates = {
        "status": status,
        "last_error": last_error,
        "updated_at": now,
    }
    if status == DatamailerOutboxStatus.RETRYING:
        retry_delta = retry_delay(event.attempt_count, exc=exc)
        updates["next_attempt_at"] = now + retry_delta
    DatamailerOutboxEvent.objects.filter(id=event.id).update(**updates)
    record_event(
        "datamailer.outbox_dispatch_failed",
        properties={
            "event_id": event.event_id,
            "event_type": event.event_type,
            "outbox_event_id": event.id,
            "status": status,
            "attempt_count": event.attempt_count,
        },
    )
    if status == DatamailerOutboxStatus.FAILED:
        logger.error(
            "Datamailer outbox event permanently FAILED: "
            "event_id=%s event_type=%s outbox_event_id=%s error=%s",
            event.event_id,
            event.event_type,
            event.id,
            last_error,
        )
        record_event(
            "datamailer.outbox_failed",
            properties={
                "event_id": event.event_id,
                "event_type": event.event_type,
                "outbox_event_id": event.id,
                "status": status,
                "reason": last_error,
            },
        )


def mark_failed(event, message):
    now = timezone.now()
    DatamailerOutboxEvent.objects.filter(id=event.id).update(
        status=DatamailerOutboxStatus.FAILED,
        last_error=message,
        updated_at=now,
    )
    logger.error(
        "Datamailer outbox event permanently FAILED: "
        "event_id=%s event_type=%s outbox_event_id=%s reason=%s",
        event.event_id,
        event.event_type,
        event.id,
        message,
    )
    record_event(
        "datamailer.outbox_failed",
        properties={
            "event_id": event.event_id,
            "event_type": event.event_type,
            "outbox_event_id": event.id,
            "status": DatamailerOutboxStatus.FAILED,
            "reason": message,
        },
    )


def json_response_payload(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        return {"items": value}
    if value in (None, "", True, False):
        return {}
    response_value = str(value)
    return {"value": response_value}
