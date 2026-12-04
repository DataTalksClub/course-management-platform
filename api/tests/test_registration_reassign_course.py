from datetime import datetime
import json
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.test import Client, TestCase, override_settings

from accounts.models import CustomUser, Token
from courses.models import (
    ApplicationNotification,
    Course,
    CourseRegistration,
    Enrollment,
    Homework,
    RegistrationCampaign,
    Submission,
)
from data.models import DatamailerOutboxEvent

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
        ):
            with self.captureOnCommitCallbacks(execute=True):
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
        self.assertEqual(data["relay_removed_count"], 2)
        self.assertEqual(data["relay_upserted_count"], 2)
        self.assertEqual(data["emails_queued"], 0)
        mock_notify.assert_not_called()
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

        # Learner enrollment & submission history preserved
        self.assertTrue(
            Enrollment.objects.filter(pk=self.late_enrollment.pk).exists()
        )
        self.assertTrue(
            Submission.objects.filter(pk=self.late_submission.pk).exists()
        )

        # Relay outbox events: only eligible registrations removed & upserted,
        # no contact_payload (so consent/suppression is untouched).
        removes = list(
            DatamailerOutboxEvent.objects.filter(
                event_type="recipient_list.member_remove"
            )
        )
        # late_reg_1 (pending -> 1 remove) + late_reg_2 (approved -> 2 removes)
        self.assertEqual(len(removes), 3)
        removed_keys = {
            (e.payload["list_key"], e.payload["source_object_key"])
            for e in removes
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

        bulk_upserts = list(
            DatamailerOutboxEvent.objects.filter(
                event_type="recipient_list.members_bulk_upsert"
            )
        )
        self.assertEqual(len(bulk_upserts), 2)
        upserts_by_list = {
            e.payload["list_key"]: e.payload["member_sync_payload"]
            for e in bulk_upserts
        }
        self.assertEqual(
            set(upserts_by_list),
            {"ml-zoomcamp", "ml-zoomcamp:@approved"},
        )
        self.assertEqual(
            {m["source_object_key"] for m in upserts_by_list["ml-zoomcamp"]["members"]},
            {
                f"registration:{self.late_reg_1.pk}",
                f"registration:{self.late_reg_2.pk}",
            },
        )
        self.assertEqual(
            {
                m["source_object_key"]
                for m in upserts_by_list["ml-zoomcamp:@approved"]["members"]
            },
            {f"registration:{self.late_reg_2.pk}"},
        )

        # Idempotent re-run does nothing
        with self.captureOnCommitCallbacks(execute=True):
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
