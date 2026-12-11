#!/usr/bin/env python3
"""Hourly live check that the site and API serve one healthy generation.

Reads only the site manifest and the API's /health, so it uses none of the
API's daily search budget. Skips while a publication or rollback is running,
when the two surfaces can legitimately differ. Prints the generation id it
checked to $GITHUB_OUTPUT as generation_id for the daily full check.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_task22_surfaces import (  # noqa: E402
    DEFAULT_API_URL,
    DEFAULT_PAGES_URL,
    assert_generation_metadata,
    fetch_json,
)

PUBLICATION_WORKFLOWS = ("update-data.yml", "deploy.yml", "publish-homepage.yml")


def check_once(fetch: Callable[[str], dict[str, Any]], pages_url: str, api_url: str) -> str:
    stamp = urllib.parse.urlencode({"ts": time.time_ns()})
    manifest = fetch(f"{pages_url.rstrip('/')}/data/manifest.json?{stamp}")
    generation_id = manifest.get("generationId")
    if not generation_id:
        raise AssertionError("Live manifest has no generationId")
    health = fetch(f"{api_url.rstrip('/')}/health?{stamp}")
    if health.get("status") != "ok":
        raise AssertionError(f"API health status is {health.get('status')!r}")
    # Budget and embedding fallbacks are designed behaviour; generations must still match.
    assert_generation_metadata(health, generation_id, "API health", allow_embedding_fallback=True)
    return generation_id


def publication_running(repo: str, token: str) -> str | None:
    for workflow in PUBLICATION_WORKFLOWS:
        for status in ("in_progress", "queued", "waiting", "pending", "requested"):
            request = urllib.request.Request(
                f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/runs?branch=main&status={status}&per_page=1",
                headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}"},
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                if json.load(response).get("total_count", 0):
                    return workflow
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages-base-url", default=DEFAULT_PAGES_URL)
    parser.add_argument("--api-base-url", default=DEFAULT_API_URL)
    parser.add_argument("--attempts", type=int, default=5)
    parser.add_argument("--interval-seconds", type=int, default=60)
    args = parser.parse_args()

    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    def skip_during_publication():
        running = publication_running(repo, token) if repo and token else None
        if running:
            print(f"Skipped: {running} is running, so surfaces may legitimately differ.")
            return True
        return False

    last_error: BaseException | None = None
    for attempt in range(1, args.attempts + 1):
        if skip_during_publication():
            return 0
        try:
            generation_id = check_once(fetch_json, args.pages_base_url, args.api_base_url)
            print(f"Live check passed: site and API serve {generation_id} (attempt {attempt}).")
            if os.environ.get("GITHUB_OUTPUT"):
                with open(os.environ["GITHUB_OUTPUT"], "a") as out:
                    out.write(f"generation_id={generation_id}\n")
            return 0
        except Exception as error:  # network errors and mismatches both retry
            last_error = error
            print(f"Live check attempt {attempt} failed: {error}", file=sys.stderr)
            if attempt < args.attempts:
                time.sleep(args.interval_seconds)
    if skip_during_publication():
        return 0
    print(f"::error title=Live check failed::{last_error}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
