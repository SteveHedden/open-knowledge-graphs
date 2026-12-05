"""Exclude local working records from Git and published artifacts."""
from pathlib import PurePosixPath
import subprocess

PRIVATE_PATHS = (
    "audits", "jobs/audits", "curation/classification-reviews",
    "curation/classification-reviews.ttl", "data/classification-evidence",
    "data/classification-contexts", "data/classification-history",
    "data/classification-backlog.json",
)


def is_private_path(path):
    value = PurePosixPath(path).as_posix()
    return any(value == prefix or value.startswith(prefix + "/") for prefix in PRIVATE_PATHS)


if __name__ == "__main__":
    paths = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    forbidden = [path for path in paths if path and is_private_path(path)]
    if forbidden:
        raise SystemExit(f"Private working files must remain untracked ({len(forbidden)} found).")
