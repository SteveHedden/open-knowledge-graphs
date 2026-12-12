#!/usr/bin/env python3
"""Track failures using actual check evidence and ordered, idempotent run state."""
from __future__ import annotations
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

LABEL = "ops"
MARKER = "<!-- okg-workflow-tracker -->"
STATE_RE = re.compile(r"<!-- okg-workflow-state: (.+?) -->")
FAILED = {"failure", "timed_out", "startup_failure", "action_required"}
Api = Callable[[str, str, dict[str, Any] | None], Any]
HEALTH = "Live Health Check"
BASIC = "basic health"
SEARCH = "search health"
PROOFS = {
    "Publish Catalog Generation": (
        "Verify live API, vector generation, and all local MCP search tools",
        "Verify explicit semantic bootstrap across API and MCP tools",
    ),
    "Publish Homepage": ("Verify homepage and catalog live",),
    "Roll Back Catalog Generation": (
        "Verify rollback API, vector generation, and all local MCP search tools",
    ),
}


def github_api(repo: str, token: str) -> Api:
    def call(method, path, payload=None):
        request = urllib.request.Request(
            f"https://api.github.com/repos/{repo}{path}",
            data=json.dumps(payload).encode() if payload is not None else None,
            method=method, headers={"Accept": "application/vnd.github+json",
                                    "Authorization": f"Bearer {token}",
                                    "X-GitHub-Api-Version": "2022-11-28"})
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read()
            return json.loads(body) if body else None
    return call


def paged(api, path, key=None):
    for page in range(1, 10001):
        separator = "&" if "?" in path else "?"
        result = api("GET", f"{path}{separator}per_page=100&page={page}", None)
        items = result.get(key, []) if key else result
        yield from items
        if len(items) < 100:
            return
    raise RuntimeError("GitHub pagination limit reached")


def order(run):
    return int(run["run_number"]), int(run.get("run_attempt", 1))


def scopes(workflow):
    return (BASIC, SEARCH) if workflow == HEALTH else ("publication",)


def outcome(workflow, scope, run, jobs):
    """None means no evidence; never infer recovery just from a green run."""
    if run.get("conclusion") in ("cancelled", "skipped", None):
        return None
    selected = jobs
    if workflow == HEALTH:
        name = "Basic live health" if scope == BASIC else "Full search health"
        selected = [job for job in jobs if job.get("name") == name]
        if not selected:
            return None
        if any(job.get("conclusion") in FAILED for job in selected):
            return "failure"
        proof = "Confirm basic health passed" if scope == BASIC else "Verify API search and every MCP tool"
        if all(job.get("conclusion") == "success" for job in selected) and any(
            step.get("name") == proof and step.get("conclusion") == "success"
            for job in selected for step in job.get("steps", [])):
            return "success"
        return None
    if run.get("conclusion") in FAILED:
        return "failure"
    if run.get("conclusion") != "success" or not jobs or any(
        job.get("conclusion") != "success" for job in jobs):
        return None
    if workflow in PROOFS and not any(
        step.get("name") in PROOFS[workflow] and step.get("conclusion") == "success"
        for job in jobs for step in job.get("steps", [])):
        return None
    return "success"


def issue_title(workflow, scope):
    suffix = f" / {scope}" if workflow == HEALTH else ""
    return f"Workflow failing: {workflow}{suffix}"


def read_state(issue):
    match = STATE_RE.search(issue.get("body", ""))
    if not match:
        return None
    return json.loads(match.group(1))


def find_issue(api, workflow, scope):
    query = urllib.parse.urlencode({"state": "all", "labels": LABEL, "sort": "created", "direction": "desc"})
    for issue in paged(api, f"/issues?{query}"):
        if "pull_request" in issue or MARKER not in (issue.get("body") or ""):
            continue
        state = read_state(issue)
        if state and state.get("workflow") == workflow and state.get("scope") == scope:
            return issue
    return None


def ensure_label(api):
    try:
        api("GET", f"/labels/{LABEL}", None)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        api("POST", "/labels", {"name": LABEL, "color": "b60205",
                                "description": "Workflow or live-service failure, tracked automatically"})


def run_link(run):
    return f"[run {run['run_number']}, attempt {run.get('run_attempt', 1)}]({run['html_url']})"


def render(state):
    lines = [MARKER, f"<!-- okg-workflow-state: {json.dumps(state, sort_keys=True)} -->",
             f"`{state['workflow']}` / `{state['scope']}` monitoring.", "",
             f"- First failure: {state['first_failure']}",
             f"- Latest failure: {state['latest_failure']}",
             f"- Failures since this issue opened: {state['count']}"]
    if state["result"] == "success":
        lines.append(f"- Recovery verified: {state['latest_run']}")
    lines.extend(["", "Recovery requires a newer run that actually passes this check; skipped work and weaker checks do not count."])
    return "\n".join(lines)


def track(api, workflow, scope, result, run):
    issue = find_issue(api, workflow, scope)
    previous = read_state(issue) if issue else None
    if previous and order(run) <= tuple(previous["order"]):
        return "none"
    if not issue and result == "success":
        return "none"
    link = run_link(run)
    new_episode = not previous or previous["result"] == "success"
    state = dict(previous or {})
    state.update(workflow=workflow, scope=scope, order=list(order(run)), result=result, latest_run=link)
    if result == "failure":
        state.update(first_failure=link if new_episode else previous["first_failure"],
                     latest_failure=link, count=1 if new_episode else previous["count"] + 1)
    body = render(state)
    if not issue:
        ensure_label(api)
        api("POST", "/issues", {"title": issue_title(workflow, scope), "labels": [LABEL], "body": body})
        return "open"
    # Keep the last processed order even on a closed issue, for delayed events.
    target = "open" if result == "failure" else "closed"
    payload = {"body": body, "state": target}
    if target == "closed":
        payload["state_reason"] = "completed"
    api("PATCH", f"/issues/{issue['number']}", payload)
    # The state change and recovery evidence are one idempotent write. Do not
    # add a separate comment that can duplicate or be lost after partial failure.
    return "close" if result == "success" else "update"


def reconcile(api, event_run):
    """Reconcile newest meaningful results, not delivery order of workflow events."""
    workflow = event_run["name"]
    if event_run.get("head_branch") != "main":
        return []
    # Include newer completed runs, so a delayed first failure cannot open an
    # incident after recovery even when no tracking issue existed previously.
    query = urllib.parse.urlencode({"branch": "main", "status": "completed"})
    runs = {event_run["id"]: event_run}
    for run in paged(api, f"/actions/workflows/{event_run['workflow_id']}/runs?{query}", "workflow_runs"):
        if int(run["run_number"]) < int(event_run["run_number"]):
            break
        if run.get("head_branch") == "main" and order(run) >= order(event_run):
            runs[run["id"]] = run
    pending = set(scopes(workflow))
    actions = []
    for run in sorted(runs.values(), key=order, reverse=True):
        if run.get("conclusion") in ("cancelled", "skipped", None):
            continue
        jobs = list(paged(api, f"/actions/runs/{run['id']}/attempts/{run.get('run_attempt', 1)}/jobs", "jobs"))
        for scope in sorted(pending):
            result = outcome(workflow, scope, run, jobs)
            if result is not None:
                actions.append((scope, track(api, workflow, scope, result, run)))
                pending.remove(scope)
        if not pending:
            break
    return actions


def main():
    with open(os.environ["GITHUB_EVENT_PATH"]) as source:
        run = json.load(source)["workflow_run"]
    api = github_api(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
    print(json.dumps(reconcile(api, run)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
