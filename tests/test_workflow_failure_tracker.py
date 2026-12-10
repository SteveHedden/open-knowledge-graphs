"""Network-free tests for the workflow failure tracker and its workflow."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github/workflows/scripts/workflow_failure_tracker.py"
WORKFLOW = ROOT / ".github/workflows/track-failures.yml"

spec = importlib.util.spec_from_file_location("workflow_failure_tracker", SCRIPT)
tracker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tracker)

URL = "https://github.com/o/r/actions/runs/1"
STARTED = "2026-12-10T13:46:59Z"


class FakeApi:
    def __init__(self, issues=None, jobs=None):
        self.issues = issues or []
        self.jobs = jobs or []
        self.calls = []

    def __call__(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if method == "GET" and path.startswith("/issues?"):
            return self.issues
        if method == "GET" and "/jobs" in path:
            return {"jobs": self.jobs}
        if method == "GET" and path.startswith("/labels/"):
            return {"name": "ops"}
        return {}

    def writes(self):
        return [(m, p) for m, p, _ in self.calls if m != "GET"]


def open_issue(body):
    return {"number": 7, "title": "Workflow failing: Publish", "body": body}


class TrackerTests(unittest.TestCase):
    def test_first_failure_opens_one_labelled_issue(self):
        api = FakeApi()
        self.assertEqual(tracker.track(api, "Publish", "failure", "1", URL, STARTED), "open")
        self.assertEqual(api.writes(), [("POST", "/issues")])
        payload = api.calls[-1][2]
        self.assertEqual(payload["labels"], ["ops"])
        self.assertIn("Failures since this issue opened: 1", payload["body"])

    def test_repeat_failure_updates_body_without_commenting(self):
        body = tracker.failure_body("Publish", "- First failure: A", "A", 3)
        api = FakeApi(issues=[open_issue(body)])
        self.assertEqual(tracker.track(api, "Publish", "timed_out", "1", URL, STARTED), "update")
        self.assertEqual(api.writes(), [("PATCH", "/issues/7")])
        new_body = api.calls[-1][2]["body"]
        self.assertIn("Failures since this issue opened: 4", new_body)
        self.assertIn("- First failure: A", new_body)

    def test_success_closes_with_a_comment(self):
        api = FakeApi(issues=[open_issue("")], jobs=[{"conclusion": "success"}])
        self.assertEqual(tracker.track(api, "Publish", "success", "1", URL, STARTED), "close")
        self.assertEqual(api.writes(), [("POST", "/issues/7/comments"), ("PATCH", "/issues/7")])

    def test_success_with_a_skipped_job_is_not_recovery(self):
        api = FakeApi(issues=[open_issue("")], jobs=[{"conclusion": "success"}, {"conclusion": "skipped"}])
        self.assertEqual(tracker.track(api, "Publish", "success", "1", URL, STARTED), "none")
        self.assertEqual(api.writes(), [])

    def test_success_without_an_open_issue_does_nothing(self):
        api = FakeApi()
        self.assertEqual(tracker.track(api, "Publish", "success", "1", URL, STARTED), "none")
        self.assertEqual(api.writes(), [])

    def test_other_titles_and_pull_requests_are_not_matched(self):
        pr = {"number": 8, "title": "Workflow failing: Publish", "pull_request": {}}
        other = {"number": 9, "title": "Workflow failing: Publish Homepage"}
        api = FakeApi(issues=[pr, other])
        self.assertEqual(tracker.track(api, "Publish", "failure", "1", URL, STARTED), "open")


class TrackerWorkflowContractTests(unittest.TestCase):
    def setUp(self):
        self.workflow = WORKFLOW.read_text()

    def test_watches_every_main_workflow_that_publishes_or_checks(self):
        for name in ("Refresh Resources Software and Jobs", "Publish Catalog Generation",
                     "Publish Homepage", "Roll Back Catalog Generation", "Live Health Check"):
            self.assertIn(f'- "{name}"', self.workflow)
        self.assertIn("branches: [main]", self.workflow)

    def test_watched_names_match_real_workflows(self):
        names = set()
        for path in (ROOT / ".github/workflows").glob("*.yml"):
            first = next(line for line in path.read_text().splitlines() if line.startswith("name:"))
            names.add(first.split(":", 1)[1].strip())
        for line in self.workflow.splitlines():
            stripped = line.strip()
            if stripped.startswith('- "'):
                self.assertIn(stripped[3:-1], names)

    def test_least_privilege(self):
        self.assertIn("permissions:\n  actions: read\n  issues: write\n", self.workflow)
        self.assertNotIn("contents: write", self.workflow)


if __name__ == "__main__":
    unittest.main()
