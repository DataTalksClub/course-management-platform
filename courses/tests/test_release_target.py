from django.test import SimpleTestCase

from deploy.coolify.release_target import (
    DEV_SERVICE_UUID, release_tag, service_uuid, validate_service,
)


class ReleaseTargetTests(SimpleTestCase):
    def test_dev_tag_cannot_match_production_poller(self):
        tag = release_tag("20261027-120000", "1234567", True)
        self.assertEqual(tag, "dev-20261027-120000-1234567")
        self.assertNotRegex(tag, r"^\d{8}-\d{6}-[0-9a-f]{7}$")

    def test_production_tag_keeps_existing_format(self):
        self.assertEqual(
            release_tag("20261027-120000", "1234567", False),
            "20261027-120000-1234567",
        )

    def test_dev_selection_does_not_use_production_uuid(self):
        self.assertEqual(service_uuid(True, "production"), DEV_SERVICE_UUID)
        self.assertEqual(service_uuid(False, "production"), "production")

    def test_dev_validation_rejects_any_other_service(self):
        for uuid, name in (("production", "cmp-dev"),
                           (DEV_SERVICE_UUID, "cmp-staging")):
            with self.assertRaises(ValueError):
                validate_service(uuid, {"name": name}, True)
        validate_service(DEV_SERVICE_UUID, {"name": "cmp-dev"}, True)


class ScoringOwnershipTests(SimpleTestCase):
    """2026-12-07 19:59Z: prod web-only compose gained
    CMP_EMBEDDED_SCORING_WORKER '0' with no worker service, the follower
    mirrored it to public web, and nothing ran scoring
    (scoring:success_stale). The deploy step must restore the owner."""

    WEB_ONLY = (
        "services:\n"
        "  web:\n"
        "    image: 'ghcr.io/x/cmp:1'\n"
        "    environment:\n"
        "      CMP_RUN_MIGRATIONS: '1'\n"
        "      CMP_EMBEDDED_SCORING_WORKER: '0'\n"
        "      VERSION: '1'\n"
    )

    def test_web_only_compose_enables_embedded_scoring(self):
        from deploy.coolify.release_target import set_scoring_ownership

        out = set_scoring_ownership(self.WEB_ONLY)
        self.assertIn('      CMP_EMBEDDED_SCORING_WORKER: "1"\n', out)
        self.assertNotIn("CMP_EMBEDDED_SCORING_WORKER: '0'", out)
        self.assertIn("      VERSION: '1'\n", out)

    def test_web_only_compose_without_flag_gets_explicit_enable(self):
        from deploy.coolify.release_target import set_scoring_ownership

        raw = self.WEB_ONLY.replace("      CMP_EMBEDDED_SCORING_WORKER: '0'\n", "")
        out = set_scoring_ownership(raw)
        # Explicit "1" so the rolling follower overwrites a stale public "0".
        self.assertEqual(out.count("CMP_EMBEDDED_SCORING_WORKER"), 1)
        self.assertIn('CMP_EMBEDDED_SCORING_WORKER: "1"', out)

    def test_dedicated_worker_keeps_embedded_scoring_off(self):
        from deploy.coolify.release_target import set_scoring_ownership

        raw = self.WEB_ONLY.replace("'0'", "'1'") + (
            "  worker:\n"
            "    command: [\"python\", \"manage.py\", \"run_scoring_worker\"]\n"
            "    environment:\n"
            "      CMP_RUN_MIGRATIONS: '0'\n"
        )
        out = set_scoring_ownership(raw)
        web = out.split("  worker:")[0]
        self.assertIn('CMP_EMBEDDED_SCORING_WORKER: "0"', web)
        self.assertNotIn("EMBEDDED", out.split("  worker:")[1])

    def test_deploy_workflow_applies_scoring_ownership(self):
        from pathlib import Path

        workflow = (
            Path(__file__).resolve().parents[2]
            / ".github/workflows/deploy-coolify.yml"
        ).read_text()
        self.assertIn("set_scoring_ownership(", workflow)
