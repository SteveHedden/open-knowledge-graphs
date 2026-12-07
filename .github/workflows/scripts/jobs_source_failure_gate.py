#!/usr/bin/env python3
"""Decide whether jobs source failures should fail the nightly run.

A failed source keeps last-good postings when available (task42_nightly marks
it ``retained-last-good`` or, without prior data, ``isolated-failure``), and the snapshot with every
other source's changes has already been stored. Failing the job for that
fails the whole "Refresh Resources Software and Jobs" batch, and the catalog
publication gate then skips publishing. Partial failures therefore raise a
warning; the gate fails when counts are missing or invalid, no sources were
selected, or every selected source failed.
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
        return Decision(True, "error", "Jobs refresh produced missing or invalid source/failure counts; see the refresh step.")
    if selected <= 0 or failed < 0 or failed > selected:
        return Decision(True, "error", f"Invalid jobs refresh counts: {failed} failures, {selected} selected sources.")
    if failed == 0:
        return Decision(False, "ok", "No jobs source failures reported; sources not due for refresh may have been retained.")
    if failed == selected:
        return Decision(True, "error", f"All {failed} selected jobs sources failed to refresh.")
    return Decision(
        False,
        "warning",
        f"{failed} of {selected} jobs sources failed to refresh. Last-good postings were "
        "retained where available. Partial source failures do not block publication; "
        "all other refresh and validation steps must still succeed. "
        "Fix the sources listed in the logs.",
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
