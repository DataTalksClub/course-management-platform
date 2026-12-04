from datetime import datetime, timedelta
import json
from unittest.mock import patch
from zoneinfo import ZoneInfo

import requests
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from accounts.models import CustomUser, Token
from course_management.datamailer.client_chunking import (
    MAX_REQUEST_BODY_BYTES,
    request_body_size,
)
from course_management.datamailer_outbox_dispatch import (
    dispatch_datamailer_outbox_event,
)
from course_management.datamailer_outbox_runs import (
    process_due_datamailer_outbox,
)
from courses.models import (
    ApplicationNotification,
    Course,
    CourseRegistration,
    Enrollment,
    Homework,
    RegistrationCampaign,
    Submission,
)
from courses.registration_course_reassignment import (
    reassign_registration_course,
)
from data.models import (
    DatamailerContactEvent,
    DatamailerOutboxEvent,
    DatamailerOutboxStatus,
    DatamailerSendAudit,
)

BERLIN = ZoneInfo("Europe/Berlin")


@override_settings(
    RELAY_URL="https://relay.example.com",
    RELAY_API_KEY="test-key",
    RELAY_CLIENT="cmp",
    RELAY_AUDIENCE="dtc",
    RELAY_OUTBOX_DISPATCH_IMMEDIATELY=False,
)
class ReassignRegistrationCourseAPITests(TestCase):
    def setUp(self):
        self.client = Client()
        self.staff = CustomUser.objects.create(
            username="staff@example.com",
            email="staff@example.com",
            is_staff=True,
        )
        self.staff_token = Token.objects.create(user=self.staff)
        self.regular = CustomUser.objects.create(
            username="user@example.com",
            email="user@example.com",
            is_staff=False,
        )
        self.regular_token = Token.objects.create(user=self.regular)

        self.course = Course.objects.create(
            slug="ml-zoomcamp-2026",
            title="Machine Learning Zoomcamp 2026",
        )
        self.campaign = RegistrationCampaign.objects.create(
            slug="ml-zoomcamp",
            title="Machine Learning Zoomcamp",
            current_course=None,
        )
        self.homework = Homework.objects.create(
            course=self.course,
            slug="hw1",
            title="Homework 1",
            due_date=datetime(2026, 10, 1, 23, 59, 0, tzinfo=BERLIN),
        )

        # Retained registration (before Sep 28, 2026 00:00 Europe/Berlin)
        self.learner = CustomUser.objects.create(
            username="early@example.com",
            email="early@example.com",
        )
        self.early_reg = self._make_reg(
            "early@example.com",
            created_at=datetime(2026, 9, 27, 23, 59, 0, tzinfo=BERLIN),
            user=self.learner,
            status=CourseRegistration.Status.APPROVED,
            accepted_newsletter=True,
            accepted_nebius_sharing=True,
            email_confirmed=True,
        )
        self.enrollment, _ = Enrollment.objects.get_or_create(
            student=self.learner,
            course=self.course,
        )
        self.submission = Submission.objects.create(
            homework=self.homework,
            student=self.learner,
            enrollment=self.enrollment,
        )

        # Eligible late registrations (>= Sep 28, 2026 00:00 Europe/Berlin)
        self.late_learner = CustomUser.objects.create(
            username="late1@example.com",
            email="late1@example.com",
        )
        self.late_reg_1 = self._make_reg(
            "late1@example.com",
            created_at=datetime(2026, 9, 28, 0, 0, 0, tzinfo=BERLIN),
            user=self.late_learner,
            status=CourseRegistration.Status.PENDING,
            accepted_newsletter=True,
            accepted_nebius_sharing=False,
            email_confirmed=True,
            email_confirmation_token="tok-late-1",
            source="xsell",
            utm_source="telegram",
        )
        self.late_enrollment = Enrollment.objects.create(
            student=self.late_learner,
            course=self.course,
        )
        self.late_submission = Submission.objects.create(
            homework=self.homework,
            student=self.late_learner,
            enrollment=self.late_enrollment,
        )
        self.late_reg_2 = self._make_reg(
            "late2@example.com",
            created_at=datetime(2026, 10, 15, 12, 0, 0, tzinfo=BERLIN),
            status=CourseRegistration.Status.APPROVED,
            accepted_newsletter=False,
            email_confirmed=False,
        )

    def _make_reg(self, email, *, created_at, **extra):
        reg = CourseRegistration.objects.create(
            campaign=self.campaign,
            course=self.course,
            email=email,
            name="Test Learner",
            country="DE",
            region="Europe",
            role=CourseRegistration.Role.DATA_SCIENTIST,
            **extra,
        )
        CourseRegistration.objects.filter(pk=reg.pk).update(
            created_at=created_at
        )
        reg.refresh_from_db()
        return reg

    def _post(self, body, *, token=None, campaign_slug="ml-zoomcamp"):
        headers = {}
        if token is not None:
            headers["HTTP_AUTHORIZATION"] = f"Token {token}"
        return self.client.post(
            f"/api/registration-campaigns/{campaign_slug}/"
            "registrations/reassign-course/",
            data=json.dumps(body),
            content_type="application/json",
            **headers,
        )

    def test_requires_staff_token(self):
        res_unauth = self._post({"to_course": None})
        self.assertEqual(res_unauth.status_code, 401)

        res_non_staff = self._post(
            {"to_course": None}, token=self.regular_token.key
        )
        self.assertEqual(res_non_staff.status_code, 403)

    def test_dry_run_counts_without_mutating(self):
        before_outbox = DatamailerOutboxEvent.objects.count()
        before_notifications = ApplicationNotification.objects.count()
        with self.captureOnCommitCallbacks(execute=True):
            res = self._post(
                {
                    "from_course": "ml-zoomcamp-2026",
                    "to_course": None,
                    "created_from": "2026-09-28T00:00:00+02:00",
                    "dry_run": True,
                },
                token=self.staff_token.key,
            )

        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(
            data,
            {
                "applied": False,
                "campaign": "ml-zoomcamp",
                "from_course": "ml-zoomcamp-2026",
                "to_course": None,
                "campaign_total": 3,
                "matched_count": 2,
                "eligible_count": 2,
                "reassigned_count": 0,
                "retained_count": 1,
                "target_count_before": 0,
                "target_count_after": 0,
                "relay_removed_count": 0,
                "relay_upserted_count": 0,
                "relay_skipped_count": 0,
                "relay_events_queued": 0,
                "emails_queued": 0,
            },
        )
        self.late_reg_1.refresh_from_db()
        self.late_reg_2.refresh_from_db()
        self.assertEqual(self.late_reg_1.course_id, self.course.pk)
        self.assertEqual(self.late_reg_2.course_id, self.course.pk)
        self.assertEqual(DatamailerOutboxEvent.objects.count(), before_outbox)
        self.assertEqual(
            ApplicationNotification.objects.count(), before_notifications
        )

    def test_apply_preserves_identity_consent_history_and_reconciles_relay(
        self,
    ):
        DatamailerOutboxEvent.objects.all().delete()
        ApplicationNotification.objects.all().delete()

        with patch(
            "course_management.relay.application_notifications."
            "queue_application_notifications"
        ) as mock_notify, patch(
            "course_management.datamailer_outbox_dispatch."
            "dispatch_datamailer_outbox_event"
        ) as mock_dispatch:
            res = self._post(
                {
                    "from_course": "ml-zoomcamp-2026",
                    "to_course": None,
                    "created_from": "2026-09-28T00:00:00+02:00",
                    "dry_run": False,
                },
                token=self.staff_token.key,
            )

        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["applied"])
        self.assertEqual(data["campaign_total"], 3)
        self.assertEqual(data["eligible_count"], 2)
        self.assertEqual(data["reassigned_count"], 2)
        self.assertEqual(data["retained_count"], 1)
        self.assertEqual(data["target_count_before"], 0)
        self.assertEqual(data["target_count_after"], 2)
        # late_reg_1 (pending -> 1 remove) + late_reg_2 (approved -> 2 removes)
        self.assertEqual(data["relay_removed_count"], 3)
        # late_reg_1 consented (1 upsert); late_reg_2 accepted_newsletter=False (skipped)
        self.assertEqual(data["relay_upserted_count"], 1)
        self.assertEqual(data["relay_skipped_count"], 1)
        self.assertEqual(data["relay_events_queued"], 3)
        self.assertEqual(data["emails_queued"], 0)
        mock_notify.assert_not_called()
        mock_dispatch.assert_not_called()
        self.assertEqual(ApplicationNotification.objects.count(), 0)

        # Retained registration untouched
        self.early_reg.refresh_from_db()
        self.assertEqual(self.early_reg.course_id, self.course.pk)

        # Eligible registrations reassigned in place with fields preserved
        self.late_reg_1.refresh_from_db()
        self.assertIsNone(self.late_reg_1.course_id)
        self.assertEqual(self.late_reg_1.email_normalized, "late1@example.com")
        self.assertTrue(self.late_reg_1.accepted_newsletter)
        self.assertFalse(self.late_reg_1.accepted_nebius_sharing)
        self.assertTrue(self.late_reg_1.email_confirmed)
        self.assertEqual(self.late_reg_1.email_confirmation_token, "tok-late-1")
        self.assertEqual(self.late_reg_1.source, "xsell")
        self.assertEqual(self.late_reg_1.utm_source, "telegram")
        self.assertEqual(self.late_reg_1.user_id, self.late_learner.pk)

        # Non-consenting registration moved in CMP with consent flag preserved
        self.late_reg_2.refresh_from_db()
        self.assertIsNone(self.late_reg_2.course_id)
        self.assertFalse(self.late_reg_2.accepted_newsletter)

        # Learner enrollment & submission history preserved
        self.assertTrue(
            Enrollment.objects.filter(pk=self.late_enrollment.pk).exists()
        )
        self.assertTrue(
            Submission.objects.filter(pk=self.late_submission.pk).exists()
        )

        # Relay outbox events persisted in PENDING (deferred dispatch), no
        # contact_payload or contact.upsert (consent/suppression untouched).
        all_outbox = list(DatamailerOutboxEvent.objects.all())
        self.assertEqual(len(all_outbox), 3)
        for event in all_outbox:
            self.assertEqual(event.status, DatamailerOutboxStatus.PENDING)
            self.assertNotIn("contact_payload", event.payload)
            self.assertNotEqual(event.event_type, "contact.upsert")

        removes = [
            e
            for e in all_outbox
            if e.event_type == "recipient_list.members_bulk_remove"
        ]
        self.assertEqual(len(removes), 2)
        removed_keys = {
            (e.payload["list_key"], key)
            for e in removes
            for key in e.payload["source_object_keys"]
        }
        self.assertEqual(
            removed_keys,
            {
                ("ml-zoomcamp-2026", f"registration:{self.late_reg_1.pk}"),
                ("ml-zoomcamp-2026", f"registration:{self.late_reg_2.pk}"),
                (
                    "ml-zoomcamp-2026:@approved",
                    f"registration:{self.late_reg_2.pk}",
                ),
            },
        )

        bulk_upserts = [
            e
            for e in all_outbox
            if e.event_type == "recipient_list.members_bulk_upsert"
        ]
        self.assertEqual(len(bulk_upserts), 1)
        self.assertEqual(bulk_upserts[0].payload["list_key"], "ml-zoomcamp")
        self.assertEqual(
            {
                m["source_object_key"]
                for m in bulk_upserts[0].payload["member_sync_payload"][
                    "members"
                ]
            },
            {f"registration:{self.late_reg_1.pk}"},
        )

        # Idempotent re-run does nothing
        res_2 = self._post(
            {
                "from_course": "ml-zoomcamp-2026",
                "to_course": None,
                "created_from": "2026-09-28T00:00:00+02:00",
                "dry_run": False,
            },
            token=self.staff_token.key,
        )
        self.assertEqual(res_2.status_code, 200)
        self.assertEqual(res_2.json()["eligible_count"], 0)
        self.assertEqual(res_2.json()["reassigned_count"], 0)
        self.assertEqual(res_2.json()["relay_events_queued"], 0)

    def test_outbox_enqueue_failure_rolls_back_reassignment(self):
        DatamailerOutboxEvent.objects.all().delete()
        with patch(
            "courses.registration_course_reassignment."
            "enqueue_datamailer_outbox_events",
            side_effect=RuntimeError("outbox db failure"),
        ):
            with self.assertRaisesRegex(RuntimeError, "outbox db failure"):
                reassign_registration_course(
                    self.campaign,
                    None,
                    from_course=self.course,
                    created_from=datetime(2026, 9, 28, 0, 0, 0, tzinfo=BERLIN),
                    apply=True,
                )

        # Reassignment rolled back completely
        self.late_reg_1.refresh_from_db()
        self.late_reg_2.refresh_from_db()
        self.assertEqual(self.late_reg_1.course_id, self.course.pk)
        self.assertEqual(self.late_reg_2.course_id, self.course.pk)
        self.assertEqual(DatamailerOutboxEvent.objects.count(), 0)

    @override_settings(RELAY_OUTBOX_DISPATCH_IMMEDIATELY=True)
    def test_deferred_dispatch_even_when_immediate_setting_enabled(self):
        DatamailerOutboxEvent.objects.all().delete()
        with patch(
            "course_management.datamailer_outbox_dispatch."
            "dispatch_datamailer_outbox_event"
        ) as mock_dispatch:
            res = self._post(
                {
                    "from_course": "ml-zoomcamp-2026",
                    "to_course": None,
                    "created_from": "2026-09-28T00:00:00+02:00",
                    "dry_run": False,
                },
                token=self.staff_token.key,
            )

        self.assertEqual(res.status_code, 200)
        mock_dispatch.assert_not_called()
        self.assertEqual(DatamailerOutboxEvent.objects.count(), 3)
        self.assertEqual(
            DatamailerOutboxEvent.objects.filter(
                status=DatamailerOutboxStatus.PENDING
            ).count(),
            3,
        )

    def test_skips_suppressed_and_opted_out_contacts_and_respects_resubscribe(
        self,
    ):
        DatamailerOutboxEvent.objects.all().delete()
        t0 = datetime(2026, 10, 1, 10, 0, 0, tzinfo=BERLIN)
        t1 = t0 + timedelta(hours=1)
        late_ts = datetime(2026, 10, 2, 12, 0, 0, tzinfo=BERLIN)

        regs = {
            name: self._make_reg(
                f"{name}@example.com",
                created_at=late_ts,
                accepted_newsletter=True,
                status=CourseRegistration.Status.PENDING,
            )
            for name in (
                "bounced",
                "complained",
                "unsub-global",
                "unsub-course",
                "unsub-deadlines",
                "resubbed",
                "bounced-resub",
            )
        }

        DatamailerContactEvent.objects.create(
            event_id="evt-bounce",
            event_type="contact.hard_bounced",
            email="bounced@example.com",
            occurred_at=t0,
        )
        DatamailerContactEvent.objects.create(
            event_id="evt-complaint",
            event_type="contact.complained",
            email="complained@example.com",
            occurred_at=t0,
        )
        DatamailerContactEvent.objects.create(
            event_id="evt-unsub-global",
            event_type="subscription.unsubscribed",
            email="unsub-global@example.com",
            preference_key="",
            occurred_at=t0,
        )
        DatamailerContactEvent.objects.create(
            event_id="evt-unsub-course",
            event_type="subscription.unsubscribed",
            email="unsub-course@example.com",
            preference_key="email_course_updates",
            occurred_at=t0,
        )
        DatamailerContactEvent.objects.create(
            event_id="evt-unsub-deadlines",
            event_type="subscription.unsubscribed",
            email="unsub-deadlines@example.com",
            preference_key="email_deadline_reminders",
            occurred_at=t0,
        )
        DatamailerContactEvent.objects.create(
            event_id="evt-resub-1",
            event_type="subscription.unsubscribed",
            email="resubbed@example.com",
            preference_key="",
            occurred_at=t0,
        )
        DatamailerContactEvent.objects.create(
            event_id="evt-resub-2",
            event_type="subscription.resubscribed",
            email="resubbed@example.com",
            preference_key="",
            occurred_at=t1,
        )
        DatamailerContactEvent.objects.create(
            event_id="evt-bounced-resub-1",
            event_type="contact.hard_bounced",
            email="bounced-resub@example.com",
            occurred_at=t0,
        )
        DatamailerContactEvent.objects.create(
            event_id="evt-bounced-resub-2",
            event_type="subscription.resubscribed",
            email="bounced-resub@example.com",
            preference_key="",
            occurred_at=t1,
        )

        res = self._post(
            {
                "from_course": "ml-zoomcamp-2026",
                "to_course": None,
                "registration_ids": [r.pk for r in regs.values()],
                "dry_run": False,
            },
            token=self.staff_token.key,
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["reassigned_count"], 7)
        self.assertEqual(data["relay_removed_count"], 7)
        self.assertEqual(data["relay_upserted_count"], 2)
        self.assertEqual(data["relay_skipped_count"], 5)

        bulk_events = DatamailerOutboxEvent.objects.filter(
            event_type="recipient_list.members_bulk_upsert"
        )
        upserted_emails = {
            m["email"]
            for e in bulk_events
            for m in e.payload["member_sync_payload"]["members"]
        }
        self.assertEqual(
            upserted_emails,
            {"unsub-deadlines@example.com", "resubbed@example.com"},
        )

    def test_bulk_upsert_chunks_respect_provider_batch_limits(self):
        DatamailerOutboxEvent.objects.all().delete()
        late_ts = datetime(2026, 10, 5, 12, 0, 0, tzinfo=BERLIN)
        created_ids = []
        for idx in range(30):
            reg = self._make_reg(
                f"batch-learner-{idx:03d}@example.com",
                created_at=late_ts,
                accepted_newsletter=True,
                status=CourseRegistration.Status.PENDING,
            )
            created_ids.append(reg.pk)

        res = self._post(
            {
                "from_course": "ml-zoomcamp-2026",
                "to_course": None,
                "registration_ids": created_ids,
                "dry_run": False,
            },
            token=self.staff_token.key,
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["reassigned_count"], 30)
        self.assertEqual(data["relay_removed_count"], 30)
        self.assertEqual(data["relay_upserted_count"], 30)
        self.assertEqual(data["relay_skipped_count"], 0)

        bulk_events = list(
            DatamailerOutboxEvent.objects.filter(
                event_type="recipient_list.members_bulk_upsert"
            )
        )
        self.assertGreater(len(bulk_events), 1)
        self.assertEqual(data["relay_events_queued"], 1 + len(bulk_events))

        seen_keys = []
        for event in bulk_events:
            sync_payload = event.payload["member_sync_payload"]
            self.assertLessEqual(
                request_body_size(sync_payload),
                MAX_REQUEST_BODY_BYTES,
            )
            seen_keys.extend(
                m["source_object_key"] for m in sync_payload["members"]
            )
        self.assertEqual(len(seen_keys), 30)
        self.assertEqual(len(set(seen_keys)), 30)

    @override_settings(RELAY_RATE_LIMIT_BUDGET=0)
    def test_waitlist_move_of_1571_registrations_dispatches_scoped_batches(self):
        DatamailerOutboxEvent.objects.all().delete()
        registrations = CourseRegistration.objects.bulk_create(
            [
                CourseRegistration(
                    campaign=self.campaign,
                    course=self.course,
                    email=f"move-{index:04d}@example.com",
                    email_normalized=f"move-{index:04d}@example.com",
                    name="Synthetic Learner",
                    status=(
                        CourseRegistration.Status.APPROVED
                        if index < 171
                        else CourseRegistration.Status.PENDING
                    ),
                    accepted_newsletter=index % 4 == 0,
                )
                for index in range(1571)
            ]
        )
        other_campaign = RegistrationCampaign.objects.create(
            slug="other-campaign", title="Other campaign"
        )
        unrelated = CourseRegistration.objects.create(
            campaign=other_campaign,
            course=self.course,
            email="other@example.com",
            name="Other learner",
        )
        DatamailerOutboxEvent.objects.all().delete()
        keys = [f"registration:{reg.pk}" for reg in registrations]
        expected = {
            "ml-zoomcamp-2026": keys,
            "ml-zoomcamp-2026:@approved": keys[:171],
        }
        added = {"ml-zoomcamp": [], "ml-zoomcamp:@approved": []}
        seen_removals = {list_key: [] for list_key in expected}
        http_response = requests.Response()
        http_response.status_code = 200
        http_response._content = b"{}"

        def fake_relay(method, url, *, json, headers, timeout):
            self.assertEqual(method, "POST")
            self.assertEqual(headers["Authorization"], "Bearer test-key")
            self.assertEqual(json["audience"], "dtc")
            self.assertEqual(json["client"], "cmp")
            prefix = "https://relay.example.com/api/recipient-lists/"
            self.assertTrue(url.startswith(prefix))
            list_key, operation = url[len(prefix) :].split("/members/")
            if operation == "bulk-remove":
                self.assertEqual(
                    set(json), {"audience", "client", "source_object_keys"}
                )
                chunk = json["source_object_keys"]
                self.assertGreater(len(chunk), 0)
                self.assertLessEqual(len(chunk), 100)
                seen_removals[list_key].extend(chunk)
            else:
                self.assertEqual(operation, "bulk-upsert")
                self.assertEqual(seen_removals, expected)
                added[list_key].extend(
                    member["source_object_key"] for member in json["members"]
                )
            return http_response

        with patch("requests.Session.request", side_effect=fake_relay) as http:
            response = self._post(
                {
                    "from_course": self.course.slug,
                    "to_course": None,
                    "registration_ids": [reg.pk for reg in registrations]
                    + [unrelated.pk],
                    "dry_run": False,
                },
                token=self.staff_token.key,
            )
            self.assertEqual(response.status_code, 200)
            http.assert_not_called()
            counts = process_due_datamailer_outbox(limit=1000)

        result = response.json()
        self.assertEqual(result["reassigned_count"], 1571)
        self.assertEqual(result["relay_removed_count"], 1742)
        self.assertEqual(result["relay_upserted_count"], 436)
        self.assertEqual(result["relay_skipped_count"], 1178)
        self.assertEqual(result["emails_queued"], 0)
        self.assertEqual(seen_removals, expected)
        self.assertEqual(
            added, {"ml-zoomcamp": keys[::4], "ml-zoomcamp:@approved": keys[:171:4]}
        )
        unrelated.refresh_from_db()
        self.assertEqual(unrelated.course_id, self.course.pk)
        self.assertFalse(DatamailerSendAudit.objects.exists())
        removes = [
            call
            for call in http.call_args_list
            if call.args[1].endswith("/bulk-remove")
        ]
        self.assertEqual(len(removes), 18)
        self.assertEqual(http.call_count, result["relay_events_queued"])
        self.assertEqual(counts["acked"], http.call_count)
        self.assertEqual(
            DatamailerOutboxEvent.objects.values("idempotency_key").distinct().count(),
            http.call_count,
        )

    @override_settings(RELAY_RATE_LIMIT_BUDGET=0, RELAY_STRICT=False)
    def test_retry_reuses_removal_payload_and_blocks_its_upsert(self):
        DatamailerOutboxEvent.objects.all().delete()
        self.assertEqual(
            self._post(
                {
                    "from_course": self.course.slug,
                    "to_course": None,
                    "registration_ids": [self.late_reg_1.pk],
                    "dry_run": False,
                },
                token=self.staff_token.key,
            ).status_code,
            200,
        )
        removal = DatamailerOutboxEvent.objects.get(
            event_type="recipient_list.members_bulk_remove"
        )
        upsert = DatamailerOutboxEvent.objects.get(
            event_type="recipient_list.members_bulk_upsert"
        )
        ok_response = requests.Response()
        ok_response.status_code = 200
        ok_response._content = b"{}"
        with patch(
            "requests.Session.request",
            side_effect=[
                requests.Timeout("Relay response lost"),
                ok_response,
                ok_response,
            ],
        ) as http:
            process_due_datamailer_outbox()
            self.assertEqual(http.call_count, 1)
            removal.refresh_from_db()
            upsert.refresh_from_db()
            self.assertEqual(removal.status, DatamailerOutboxStatus.RETRYING)
            self.assertEqual(upsert.status, DatamailerOutboxStatus.PENDING)
            first_key = removal.idempotency_key

            dispatch_datamailer_outbox_event(upsert)
            self.assertEqual(http.call_count, 1)
            DatamailerOutboxEvent.objects.filter(pk=removal.pk).update(
                next_attempt_at=timezone.now()
            )
            dispatch_datamailer_outbox_event(removal)
            dispatch_datamailer_outbox_event(upsert)

        first_remove, retried_remove, add = http.call_args_list
        self.assertEqual(first_remove, retried_remove)
        self.assertTrue(first_remove.args[1].endswith("/bulk-remove"))
        self.assertTrue(add.args[1].endswith("/bulk-upsert"))
        removal.refresh_from_db()
        upsert.refresh_from_db()
        self.assertEqual(removal.idempotency_key, first_key)
        self.assertEqual(removal.attempt_count, 2)
        self.assertEqual(removal.status, DatamailerOutboxStatus.ACKED)
        self.assertEqual(upsert.status, DatamailerOutboxStatus.ACKED)

    @override_settings(RELAY_RATE_LIMIT_BUDGET=0)
    def test_queued_legacy_removal_still_dispatches(self):
        DatamailerOutboxEvent.objects.all().delete()
        event = DatamailerOutboxEvent.objects.create(
            event_type="recipient_list.member_remove",
            event_id="legacy-reassignment-test",
            idempotency_key="recipient-list.member-remove:reassign:old",
            ordering_key="registration:123",
            payload={
                "list_key": self.course.slug,
                "source_object_key": "registration:123",
                "label": "registration_reassign",
                "object_id": 123,
            },
            occurred_at=timezone.now(),
        )
        response = requests.Response()
        response.status_code = 204
        with patch("requests.Session.request", return_value=response) as http:
            dispatch_datamailer_outbox_event(event)
        http.assert_called_once()
        self.assertEqual(
            http.call_args.args,
            (
                "DELETE",
                "https://relay.example.com/api/recipient-lists/"
                f"{self.course.slug}/members/registration:123",
            ),
        )
        self.assertEqual(
            http.call_args.kwargs["json"], {"audience": "dtc", "client": "cmp"}
        )
        event.refresh_from_db()
        self.assertEqual(event.status, DatamailerOutboxStatus.ACKED)

    @override_settings(RELAY_URL="", RELAY_API_KEY="")
    def test_relay_unconfigured_reports_zero_relay_counts(self):
        DatamailerOutboxEvent.objects.all().delete()
        res = self._post(
            {
                "from_course": "ml-zoomcamp-2026",
                "to_course": None,
                "created_from": "2026-09-28T00:00:00+02:00",
                "dry_run": False,
            },
            token=self.staff_token.key,
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["reassigned_count"], 2)
        self.assertEqual(data["relay_removed_count"], 0)
        self.assertEqual(data["relay_upserted_count"], 0)
        self.assertEqual(data["relay_skipped_count"], 0)
        self.assertEqual(data["relay_events_queued"], 0)
        self.assertEqual(DatamailerOutboxEvent.objects.count(), 0)

    def test_validation_errors(self):
        res_missing = self._post({}, token=self.staff_token.key)
        self.assertEqual(res_missing.status_code, 400)

        res_same = self._post(
            {"from_course": "ml-zoomcamp-2026", "to_course": "ml-zoomcamp-2026"},
            token=self.staff_token.key,
        )
        self.assertEqual(res_same.status_code, 409)

        res_naive = self._post(
            {"to_course": None, "created_from": "2026-09-28T00:00:00"},
            token=self.staff_token.key,
        )
        self.assertEqual(res_naive.status_code, 400)

        res_missing_course = self._post(
            {"to_course": "does-not-exist"}, token=self.staff_token.key
        )
        self.assertEqual(res_missing_course.status_code, 404)
