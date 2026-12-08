import json
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from data.models import (
    CmpJobState,
    DatamailerOutboxEvent,
    DatamailerOutboxStatus,
)
from course_management.relay.application_notifications import (
    approved_without_send_classification,
)
from courses.models import ApplicationNotification
from courses.models.scoring_job import ScoringJob

LIMITS = {'outbox': 300, 'health': 900, 'reminders': 26*3600, 'digest': 26*3600, 'scoring': 600}


def worker_alarms(now=None):
    now = now or timezone.now()
    states = {s.job: s for s in CmpJobState.objects.all()}
    alarms = []
    for job, limit in LIMITS.items():
        state = states.get(job)
        if state is None or state.last_success_at is None or (now-state.last_success_at).total_seconds() > limit:
            alarms.append(f'{job}:success_stale')
        if state and state.last_failed_at and (state.last_success_at is None or state.last_failed_at > state.last_success_at):
            alarms.append(f'{job}:failed')
    overdue = DatamailerOutboxEvent.objects.filter(
        status__in=['pending','retrying'],
        next_attempt_at__lt=now-timezone.timedelta(seconds=300),
    ).exists()
    abandoned = DatamailerOutboxEvent.objects.filter(
        status='processing', last_attempt_at__lt=now-timezone.timedelta(seconds=540),
    ).exists()
    if overdue or abandoned:
        alarms.append('outbox:backlog_age')
    recent_failed_outbox = DatamailerOutboxEvent.objects.filter(
        status=DatamailerOutboxStatus.FAILED,
        updated_at__gte=now - timezone.timedelta(hours=24),
    ).exists()
    if recent_failed_outbox and 'outbox:failed' not in alarms:
        alarms.append('outbox:failed')
    if ApplicationNotification.objects.filter(status='failed').exists():
        alarms.append('application_notifications:failed')
    if ApplicationNotification.objects.filter(
        status__in=['pending', 'processing'],
        created_at__lt=now-timezone.timedelta(seconds=600),
    ).exists():
        alarms.append('application_notifications:backlog_age')
    if approved_without_send_classification(now=now)["actionable"].exists():
        alarms.append('application_notifications:approved_without_send')
    if ScoringJob.objects.filter(
        status__in=['queued', 'processing'],
        created_at__lt=now-timezone.timedelta(seconds=600),
    ).exists():
        alarms.append('scoring:backlog_age')
    if ScoringJob.objects.filter(
        status='processing',
        started_at__lt=now-timezone.timedelta(seconds=1800),
    ).exists():
        alarms.append('scoring:stuck')
    return alarms


def worker_info(now=None):
    """Payload-free, non-alarming counts of verified terminal dispositions."""
    gaps = approved_without_send_classification(now=now or timezone.now())
    return {
        f'approved_without_send_{name}': qs.count() for name, qs in gaps.items()
    }


class Command(BaseCommand):
    help = 'Independent worker success/age alarm; exits nonzero on stale work.'

    def handle(self, *args, **options):
        now = timezone.now()
        alarms = worker_alarms(now=now)
        self.stdout.write(json.dumps({
            'status': 'warning' if alarms else 'ok',
            'alarms': alarms,
            'info': worker_info(now=now),
        }))
        if alarms:
            raise CommandError('CMP worker alarm')
