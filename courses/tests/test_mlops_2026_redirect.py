from django.test import SimpleTestCase


TARGET_URL = "https://datatalks.club/courses/mlops-zoomcamp"


class MLOpsZoomcamp2026RedirectTests(SimpleTestCase):
    def test_no_slash_permanently_redirects_to_courses_mlops_zoomcamp(self):
        for method in ("get", "head"):
            with self.subTest(method=method):
                response = getattr(self.client, method)("/mlops-zoomcamp-2026")
                self.assertEqual(response.status_code, 301)
                self.assertEqual(response["Location"], TARGET_URL)

    def test_trailing_slash_permanently_redirects_to_courses_mlops_zoomcamp(self):
        for method in ("get", "head"):
            with self.subTest(method=method):
                response = getattr(self.client, method)("/mlops-zoomcamp-2026/")
                self.assertEqual(response.status_code, 301)
                self.assertEqual(response["Location"], TARGET_URL)

    def test_query_string_is_preserved_for_both_forms(self):
        for path in ("/mlops-zoomcamp-2026", "/mlops-zoomcamp-2026/"):
            with self.subTest(path=path):
                response = self.client.get(f"{path}?utm_source=github&ref=readme")
                self.assertEqual(response.status_code, 301)
                self.assertEqual(
                    response["Location"],
                    f"{TARGET_URL}?utm_source=github&ref=readme",
                )
