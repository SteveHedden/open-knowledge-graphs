#!/usr/bin/env python3
"""Keep one open `ops` issue per failing workflow on main.

Called from the Track Workflow Failures workflow after a watched workflow
completes. A failure opens the issue, or updates its body if it is already
open, so repeat failures do not send a notification each time. A success
closes it with a comment, unless the run skipped a job (for example a
publication gate that found nothing to publish), which says nothing about
recovery. Cancelled runs are ignored.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

LABEL = "ops"
MARKER = "<!-- okg-workflow-tracker -->"
FAILED = {"failure", "timed_out", "startup_failure"}
COUNT_RE = re.compile(r"^- Failures since this issue opened: (\d+)$", re.M)
FIRST_RE = re.compile(r"^- First failure: .*$", re.M)

Api = Callable[[str, str, dict[str, Any] | None], Any]


def issue_title(workflow: str) -> str:
    return f"Workflow failing: {workflow}"


def failure_body(workflow: str, first: str, latest: str, count: int) -> str:
    return (
        f"{MARKER}\n"
        f"`{workflow}` has failed on `main`.\n\n"
        f"{first}\n"
        f"- Latest failure: {latest}\n"
        f"- Failures since this issue opened: {count}\n\n"
        "This issue is updated on each further failure and closes itself on the next "
        "successful run. The linked runs hold the logs."
    )


def run_link(url: str, started: str) -> str:
    return f"[run]({url}) at {started[:16].replace('T', ' ')} UTC"


def decide(conclusion: str, skipped_jobs: bool, open_issue: dict[str, Any] | None) -> str:
    """Return one of: open, update, close, none."""
    if conclusion in FAILED:
        return "update" if open_issue else "open"
    if conclusion == "success" and open_issue and not skipped_jobs:
        return "close"
    return "none"


def updated_body(old: str, workflow: str, latest: str) -> str:
    count_match = COUNT_RE.search(old or "")
    first_match = FIRST_RE.search(old or "")
    count = int(count_match.group(1)) + 1 if count_match else 2
    first = first_match.group(0) if first_match else "- First failure: unknown"
    return failure_body(workflow, first, latest, count)


def github_api(repo: str, token: str) -> Api:
    def call(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        url = f"https://api.github.com/repos/{repo}{path}"
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(url, data=data, method=method, headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read()
            return json.loads(body) if body else None
    return call


def find_open_issue(api: Api, title: str) -> dict[str, Any] | None:
    query = urllib.parse.urlencode({"state": "open", "labels": LABEL, "per_page": 100})
    for issue in api("GET", f"/issues?{query}", None) or []:
        if issue.get("title") == title and "pull_request" not in issue:
            return issue
    return None


def run_skipped_jobs(api: Api, run_id: str) -> bool:
    jobs = (api("GET", f"/actions/runs/{run_id}/jobs?per_page=100", None) or {}).get("jobs", [])
    return any(job.get("conclusion") == "skipped" for job in jobs)


def ensure_label(api: Api) -> None:
    try:
        api("GET", f"/labels/{LABEL}", None)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        api("POST", "/labels", {"name": LABEL, "color": "b60205",
                                "description": "Workflow or live-service failure, tracked automatically"})


def track(api: Api, workflow: str, conclusion: str, run_id: str, url: str, started: str) -> str:
    title = issue_title(workflow)
    issue = find_open_issue(api, title)
    skipped = conclusion == "success" and issue is not None and run_skipped_jobs(api, run_id)
    action = decide(conclusion, skipped, issue)
    link = run_link(url, started)
    if action == "open":
        ensure_label(api)
        api("POST", "/issues", {"title": title, "labels": [LABEL],
                                "body": failure_body(workflow, f"- First failure: {link}", link, 1)})
    elif action == "update":
        api("PATCH", f"/issues/{issue['number']}", {"body": updated_body(issue.get("body", ""), workflow, link)})
    elif action == "close":
        api("POST", f"/issues/{issue['number']}/comments", {"body": f"Recovered: {link} succeeded. Closing."})
        api("PATCH", f"/issues/{issue['number']}", {"state": "closed", "state_reason": "completed"})
    return action


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--conclusion", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--run-started", required=True)
    args = parser.parse_args()
    api = github_api(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
    action = track(api, args.workflow, args.conclusion, args.run_id, args.run_url, args.run_started)
    print(f"{args.workflow}: {args.conclusion} -> {action}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
