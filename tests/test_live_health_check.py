"""Network-free tests for the hourly live health check."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".github/workflows/scripts"
WORKFLOW = ROOT / ".github/workflows/live-health.yml"

sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("live_health_check", SCRIPTS / "live_health_check.py")
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)

GEN = "20261209T123417Z-9dd4551cd77c"


def fetcher(manifest, health):
    def fetch(url):
        return manifest if "manifest.json" in url else health
    return fetch


def healthy(**overrides):
    payload = {"status": "ok", "searchMode": "semantic", "fallbackReason": None,
               "catalogGenerationId": GEN, "vectorGenerationId": GEN}
    payload.update(overrides)
    return payload


class LiveCheckTests(unittest.TestCase):
    def check(self, health, manifest=None):
        return live.check_once(fetcher({"generationId": GEN} if manifest is None else manifest, health), "https://s", "https://a")

    def test_matching_generations_pass(self):
        self.assertEqual(self.check(healthy()), GEN)

    def test_budget_fallback_with_a_reason_passes(self):
        self.assertEqual(self.check(healthy(searchMode="text-fallback", fallbackReason="daily-search-limit")), GEN)

    def test_unexplained_fallback_fails(self):
        with self.assertRaises(AssertionError):
            self.check(healthy(searchMode="text-fallback", fallbackReason=None))

    def test_api_on_another_generation_fails(self):
        with self.assertRaises(AssertionError):
            self.check(healthy(catalogGenerationId="older"))

    def test_vectors_on_another_generation_fail(self):
        with self.assertRaises(AssertionError):
            self.check(healthy(vectorGenerationId="older"))

    def test_status_not_ok_fails(self):
        with self.assertRaises(AssertionError):
            self.check(healthy(status="degraded"))

    def test_manifest_without_generation_fails(self):
        with self.assertRaises(AssertionError):
            self.check(healthy(), manifest={})


class LiveHealthWorkflowContractTests(unittest.TestCase):
    def setUp(self):
        self.workflow = WORKFLOW.read_text()

    def test_hourly_light_check_and_daily_full_check(self):
        self.assertIn('- cron: "41 * * * *"', self.workflow)
        self.assertIn('- cron: "23 9 * * *"', self.workflow)
        self.assertEqual(self.workflow.count("github.event.schedule == '23 9 * * *'"), 2)

    def test_read_only_permissions(self):
        self.assertIn("permissions:\n  actions: read\n  contents: read\n", self.workflow)
        self.assertNotIn("write", self.workflow.split("jobs:")[0])

    def test_does_not_join_the_publication_queue(self):
        self.assertNotIn("repository-publication", self.workflow)


class WorkerObservabilityConfigTests(unittest.TestCase):
    def test_api_worker_logs_are_enabled(self):
        self.assertIn("\n[observability]\nenabled = true\n", (ROOT / "api/wrangler.toml").read_text())


if __name__ == "__main__":
    unittest.main()
