#!/usr/bin/env python3
"""Report how published job postings' employers are identified.

Read-only. For every employer in a published jobs.json it says which reviewed
identity it has, if any:

- a reviewed organization record (organizationIri, from data/organizations.json)
- a reviewed owl:sameAs link in employers.ttl for its employer slug
- neither, with the reason the pipeline could not link it

It also checks the rule that one Wikidata item has one display name across
the published postings, and exits 1 if any item has more than one.

Employer identity is never evidence that a posting is relevant; this report
does not touch classification.

Usage:
    python3 scripts/employer_identity_report.py [--jobs PATH]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from rdflib import OWL, Graph

sys.path.insert(0, str(Path(__file__).resolve().parent))

from entities import EMPLOYERS_PATH, employer_uri  # noqa: E402
from live_pipeline import _normalized_identity, _organization_alias_index  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
ORGANIZATIONS_PATH = REPO_ROOT / "data" / "organizations.json"
JOBS_PATH = REPO_ROOT / "data" / "jobs" / "jobs.json"
# The classifications the site lists.
PUBLISHED_STATUSES = frozenset({"qualified", "review"})

NO_RECORD = "no organization record or reviewed employer link"
AMBIGUOUS = "name is an alias of more than one reviewed organization"
NOT_REVIEWED = "matching organization record is not evidence-reviewed"


def _qid(iri: str) -> str:
    return str(iri).rstrip("/").rsplit("/", 1)[-1]


def build_report(
    jobs: list[dict],
    organizations: list[dict],
    employer_links: dict[str, str],
    alias_index: dict[str, str | None],
) -> dict:
    reviewed = {
        organization["iri"]: organization
        for organization in organizations
        if organization.get("reviewStatus") == "evidence-reviewed" and organization.get("iri")
    }
    unreviewed_names = {
        _normalized_identity(name)
        for organization in organizations
        if organization.get("reviewStatus") != "evidence-reviewed"
        for name in [organization.get("name"), *organization.get("aliases", [])]
        if name
    }
    names_by_qid: dict[str, Counter] = defaultdict(Counter)
    linked = Counter()
    unlinked: dict[str, dict] = {}
    for record in jobs:
        if record.get("classification") not in PUBLISHED_STATUSES:
            continue
        name = str(record.get("hiringOrganization") or "")
        organization = reviewed.get(record.get("organizationIri") or "")
        if organization:
            linked["organization record"] += 1
            if organization.get("qid"):
                names_by_qid[organization["qid"]][name] += 1
            continue
        link = employer_links.get(str(employer_uri(name)))
        if link:
            linked["employers.ttl"] += 1
            names_by_qid[_qid(link)][name] += 1
            continue
        key = _normalized_identity(name)
        if key in alias_index and alias_index[key] is None:
            reason = AMBIGUOUS
        elif key in unreviewed_names:
            reason = NOT_REVIEWED
        else:
            reason = NO_RECORD
        entry = unlinked.setdefault(name, {"employer": name, "postings": 0, "reason": reason})
        entry["postings"] += 1

    organization_qids = {o.get("qid") for o in reviewed.values() if o.get("qid")}
    superseded = [
        {"employer": slug, "qid": _qid(link)}
        for slug, link in sorted(employer_links.items())
        if _qid(link) in organization_qids
    ]
    conflicts = {
        qid: dict(sorted(names.items()))
        for qid, names in sorted(names_by_qid.items())
        if len(names) > 1
    }
    return {
        "linkedPostings": dict(sorted(linked.items())),
        "qidsWithMoreThanOneDisplayName": conflicts,
        "employersTtlLinksAlsoInOrganizationRecords": superseded,
        "unlinkedEmployers": sorted(
            unlinked.values(), key=lambda item: (-item["postings"], item["employer"].casefold())
        ),
    }


def load_employer_links(path: Path = EMPLOYERS_PATH) -> dict[str, str]:
    graph = Graph()
    if path.exists():
        graph.parse(path, format="turtle")
    return {str(subject): str(item) for subject, _, item in graph.triples((None, OWL.sameAs, None))}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jobs", type=Path, default=JOBS_PATH)
    parser.add_argument("--organizations", type=Path, default=ORGANIZATIONS_PATH)
    args = parser.parse_args(argv)
    jobs = json.loads(args.jobs.read_text(encoding="utf-8"))
    organizations = json.loads(args.organizations.read_text(encoding="utf-8"))["organizations"]
    report = build_report(
        jobs, organizations, load_employer_links(), _organization_alias_index(args.organizations)
    )
    json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 1 if report["qidsWithMoreThanOneDisplayName"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
