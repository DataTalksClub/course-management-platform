import logging

from django.http import HttpResponse, HttpResponsePermanentRedirect, HttpResponseRedirect
from django.test import RequestFactory, SimpleTestCase

from course_management.redirect_usage import (
    RedirectUsageLoggingMiddleware,
    classify_user_agent,
    extract_referrer_host,
    sanitize_redirect_target,
)


class RedirectUsageLoggingTests(SimpleTestCase):
    def test_classify_user_agent(self):
        cases = [
            (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                ("human", "chrome"),
            ),
            (
                "Mozilla/5.0 (X11; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0",
                ("human", "firefox"),
            ),
            (
                "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
                ("bot", "googlebot"),
            ),
            ("Mozilla/5.0 (compatible; AhrefsBot/7.0; +http://ahrefs.com/robot/)", ("bot", "ahrefsbot")),
            ("curl/8.5.0", ("bot", "http-client")),
            ("", ("unknown", "unknown")),
            (None, ("unknown", "unknown")),
        ]
        for ua, expected in cases:
            with self.subTest(ua=ua):
                self.assertEqual(classify_user_agent(ua), expected)

    def test_extract_referrer_host(self):
        self.assertEqual(
            extract_referrer_host("https://www.google.com/search?q=mlops&user=secret"),
            "www.google.com",
        )
        self.assertEqual(extract_referrer_host(""), "direct")
        self.assertEqual(extract_referrer_host(None), "direct")

    def test_sanitize_redirect_target(self):
        self.assertEqual(
            sanitize_redirect_target("https://DataTalks.Club/courses/mlops-zoomcamp?utm=1"),
            "https://datatalks.club/courses/mlops-zoomcamp",
        )
        self.assertEqual(sanitize_redirect_target("/mlops-zoomcamp/?a=1"), "/mlops-zoomcamp/")

    def test_middleware_logs_301_without_pii(self):
        rf = RequestFactory()
        raw_ua = "Mozilla/5.0 (X11; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0"
        request = rf.get(
            "/mlops-zoomcamp-2026?email=alice@example.com",
            HTTP_HOST="courses.datatalks.club",
            HTTP_REFERER="https://github.com/DataTalksClub/mlops-zoomcamp?token=secret",
            HTTP_USER_AGENT=raw_ua,
            REMOTE_ADDR="203.0.113.42",
        )
        middleware = RedirectUsageLoggingMiddleware(
            lambda _req: HttpResponsePermanentRedirect(
                "https://datatalks.club/courses/mlops-zoomcamp?utm_source=old"
            )
        )

        with self.assertLogs("course_management.redirect_usage", level=logging.INFO) as cm:
            response = middleware(request)

        self.assertEqual(response.status_code, 301)
        self.assertEqual(len(cm.records), 1)
        record = cm.records[0]
        self.assertEqual(record.message, "redirect_301")
        self.assertEqual(record.__dict__["event"], "redirect_301")
        self.assertEqual(record.__dict__["host"], "courses.datatalks.club")
        self.assertEqual(record.__dict__["source_path"], "/mlops-zoomcamp-2026")
        self.assertEqual(
            record.__dict__["target_path"], "https://datatalks.club/courses/mlops-zoomcamp"
        )
        self.assertEqual(record.__dict__["referrer_host"], "github.com")
        self.assertEqual(record.__dict__["ua_class"], "human")
        self.assertEqual(record.__dict__["ua_family"], "firefox")

        serialized = str(record.__dict__)
        self.assertNotIn("203.0.113.42", serialized)
        self.assertNotIn("alice@example.com", serialized)
        self.assertNotIn("token=secret", serialized)
        self.assertNotIn(raw_ua, serialized)

    def test_middleware_ignores_non_301(self):
        rf = RequestFactory()
        request = rf.get("/", HTTP_HOST="courses.datatalks.club")
        for resp in (
            HttpResponse("ok", status=200),
            HttpResponseRedirect("/login"),
            HttpResponse(status=404),
        ):
            middleware = RedirectUsageLoggingMiddleware(lambda _req, r=resp: r)
            with self.assertNoLogs("course_management.redirect_usage", level=logging.INFO):
                middleware(request)
