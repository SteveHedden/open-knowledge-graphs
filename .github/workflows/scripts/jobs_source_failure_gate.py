#!/usr/bin/env python3
"""Decide whether jobs source failures should fail the nightly run.

A failed source keeps its last-good postings (task42_nightly marks it
``retained-last-good`` or ``isolated-failure``), and the snapshot with every
other source's changes has already been stored. Failing the job for that
fails the whole "Refresh Resources Software and Jobs" batch, and the catalog
publication gate then skips publishing. Partial failures therefore raise a
warning; the run fails only when the refresh produced no result or when
every selected source failed.
"""
from dataclasses import dataclass
import os
import sys


@dataclass(frozen=True)
class Decision:
    fail: bool
    level: str  # "ok", "warning" or "error"
    message: str


def decide(*, failures: str, sources: str) -> Decision:
    try:
        failed = int(failures)
        selected = int(sources)
    except (TypeError, ValueError):
        return Decision(True, "error", "Jobs refresh produced no failure count; see the refresh step.")
    if failed <= 0:
        return Decision(False, "ok", "All jobs sources refreshed.")
    if selected <= 0 or failed >= selected:
        return Decision(True, "error", f"All {failed} selected jobs sources failed to refresh.")
    return Decision(
        False,
        "warning",
        f"{failed} of {selected} jobs sources failed to refresh and kept their last-good "
        "postings. The catalog still publishes; fix the sources listed in the logs.",
    )


def main() -> int:
    decision = decide(
        failures=os.getenv("JOBS_SOURCE_FAILURES", ""),
        sources=os.getenv("JOBS_SOURCE_COUNT", ""),
    )
    if decision.level == "ok":
        print(decision.message)
    else:
        print(f"::{decision.level}::{decision.message}")
        summary = os.getenv("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as stream:
                stream.write(f"\n**Jobs sources:** {decision.message}\n")
    return 1 if decision.fail else 0


if __name__ == "__main__":
    sys.exit(main())
