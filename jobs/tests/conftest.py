"""Shared test setup for KG Jobs.

The first-party pilot merges its records with the committed aggregator
snapshot (data/jobs/jobs.json, ~1,000 records). Serializing and
SHACL-validating that merged graph twice per test dominated test time.
Pilot tests therefore get a small sample of the committed snapshot: the
first two records of each source dataset. Tests marked
``@pytest.mark.full_aggregator_snapshot`` use the whole snapshot, so the
real data is still validated on every run.

Live-pipeline tests also rebuilt the catalog mention index on every
pipeline run. It is now built once per distinct set of inputs, keyed by
the content of every file it reads.
"""

import hashlib
import sys
from functools import lru_cache
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import catalog_mentions  # noqa: E402
import first_party_pilot  # noqa: E402
import live_pipeline  # noqa: E402

_FULL_LOADER = first_party_pilot.load_aggregator_records
_BUILD_MATCH_INDEX = catalog_mentions.load_match_index
SAMPLE_PER_SOURCE = 2


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "full_aggregator_snapshot: load the whole committed aggregator jobs snapshot"
    )


@lru_cache(maxsize=1)
def _sample() -> tuple[dict, ...]:
    seen: dict[str, int] = {}
    sample = []
    for record in _FULL_LOADER():
        key = str(record.get("sourceDataset"))
        if seen.get(key, 0) < SAMPLE_PER_SOURCE:
            seen[key] = seen.get(key, 0) + 1
            sample.append(record)
    return tuple(sample)


@pytest.fixture(autouse=True)
def _small_aggregator_snapshot(request, monkeypatch):
    if request.node.get_closest_marker("full_aggregator_snapshot"):
        return
    monkeypatch.setattr(
        first_party_pilot,
        "load_aggregator_records",
        lambda path=None: [dict(record) for record in _sample()],
    )


def _match_index_key(catalog_root: Path, policy_path: Path) -> str:
    digest = hashlib.sha256()
    for path in (
        catalog_root / "data" / "page_qids.json",
        catalog_root / "data" / "ontologies.json",
        catalog_root / "data" / "software.json",
        policy_path,
    ):
        digest.update(str(path).encode())
        digest.update(path.read_bytes() if path.is_file() else b"\0missing")
    site = catalog_root / "site"
    if site.is_dir():
        for page in sorted(site.rglob("index.html")):
            digest.update(str(page.relative_to(site)).encode())
    return digest.hexdigest()


_MATCH_INDEXES: dict[str, object] = {}


def _cached_match_index(catalog_root: Path, policy_path: Path):
    key = _match_index_key(Path(catalog_root), Path(policy_path))
    if key not in _MATCH_INDEXES:
        _MATCH_INDEXES[key] = _BUILD_MATCH_INDEX(catalog_root, policy_path)
    return _MATCH_INDEXES[key]


@pytest.fixture(autouse=True)
def _reuse_catalog_match_index(monkeypatch):
    monkeypatch.setattr(live_pipeline, "load_match_index", _cached_match_index)
