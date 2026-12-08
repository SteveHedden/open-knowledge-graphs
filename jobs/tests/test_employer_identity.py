"""JOB-04: one employer, one display name.

Fixture organizations and postings are made up for these tests.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import live_pipeline  # noqa: E402
from employer_identity_report import AMBIGUOUS, NO_RECORD, NOT_REVIEWED, build_report  # noqa: E402
from entities import employer_uri  # noqa: E402
from reconcile import reconcile_records  # noqa: E402

ORG = "https://openknowledgegraphs.com/organization/example/"
ORGANIZATIONS = [
    {"iri": ORG, "name": "Example Corp", "qid": "Q1", "aliases": ["Example Jobs"],
     "reviewStatus": "evidence-reviewed"},
    {"iri": "https://openknowledgegraphs.com/organization/other/", "name": "Other", "qid": "Q2",
     "aliases": ["Shared Name"], "reviewStatus": "evidence-reviewed"},
    {"iri": "https://openknowledgegraphs.com/organization/third/", "name": "Third", "qid": "Q3",
     "aliases": ["Shared Name"], "reviewStatus": "evidence-reviewed"},
    {"iri": "https://openknowledgegraphs.com/organization/pending/", "name": "Pending Org", "qid": "Q4",
     "aliases": [], "reviewStatus": "needs-review"},
]


def posting(id_, employer, **extra):
    return {
        "id": id_, "title": "Knowledge Graph Engineer", "hiringOrganization": employer,
        "canonicalUrl": f"https://jobs.example/{id_}", "sourceUrl": f"https://jobs.example/{id_}",
        "sourceDataset": "https://openknowledgegraphs.com/jobs/source/arbeitnow",
        "sourceRecordId": id_, "location": "Remote", "classification": "qualified",
        "description": "Build knowledge graphs.", **extra,
    }


def names(tmp_path):
    path = tmp_path / "organizations.json"
    path.write_text(json.dumps({"organizations": ORGANIZATIONS}), encoding="utf-8")
    return live_pipeline._organization_display_names(path), live_pipeline._organization_alias_index(path)


def test_linked_employer_shows_the_organization_name_and_keeps_the_source_name(tmp_path):
    display, _ = names(tmp_path)
    records = [posting("a", "Example Jobs", organizationIri=ORG), posting("b", "Example Corp", organizationIri=ORG),
               posting("c", "Unlinked Ltd")]
    shown = live_pipeline.apply_organization_display_names(records, display)
    assert [r["hiringOrganization"] for r in shown] == ["Example Corp", "Example Corp", "Unlinked Ltd"]
    assert shown[0]["sourceHiringOrganization"] == "Example Jobs"
    assert "sourceHiringOrganization" not in shown[1] and "sourceHiringOrganization" not in shown[2]
    assert records[0]["hiringOrganization"] == "Example Jobs"  # input not mutated
    assert live_pipeline.apply_organization_display_names(shown, display) == shown


def test_identity_ignores_the_display_name(tmp_path):
    display, aliases = names(tmp_path)
    # Reconciliation sees exactly the record it would have seen without the
    # display name, so the employer-based fallback identity cannot move.
    source = [posting("a", "Example Jobs")]
    first = live_pipeline._prepare_for_reconciliation(source, aliases)
    assert first[0]["organizationIri"] == ORG
    shown = live_pipeline.apply_organization_display_names(first, display)
    assert shown[0]["hiringOrganization"] == "Example Corp"
    again = live_pipeline._prepare_for_reconciliation(shown, aliases)
    assert again == first
    assert reconcile_records(again) == reconcile_records(first)


def test_report_checks_one_display_name_per_qid_and_explains_unlinked_employers(tmp_path):
    display, aliases = names(tmp_path)
    linked_slug = str(employer_uri("Slug Co"))
    jobs = [
        posting("a", "Example Jobs", organizationIri=ORG),
        posting("b", "Example Corp", organizationIri=ORG),
        posting("c", "Slug Co"),
        posting("d", "Shared Name"),
        posting("e", "Pending Org"),
        posting("f", "Nobody Inc"),
        posting("g", "Nobody Inc"),
        posting("h", "Hidden Co", classification="not_match"),
    ]
    links = {linked_slug: "http://www.wikidata.org/entity/Q9", str(employer_uri("Old")): "http://www.wikidata.org/entity/Q1"}

    before = build_report(jobs, ORGANIZATIONS, links, aliases)
    assert before["qidsWithMoreThanOneDisplayName"] == {"Q1": {"Example Corp": 1, "Example Jobs": 1}}
    assert before["linkedPostings"] == {"employers.ttl": 1, "organization record": 2}
    assert before["employersTtlLinksAlsoInOrganizationRecords"] == [{"employer": str(employer_uri("Old")), "qid": "Q1"}]
    assert before["unlinkedEmployers"] == [
        {"employer": "Nobody Inc", "postings": 2, "reason": NO_RECORD},
        {"employer": "Pending Org", "postings": 1, "reason": NOT_REVIEWED},
        {"employer": "Shared Name", "postings": 1, "reason": AMBIGUOUS},
    ]

    after = build_report(live_pipeline.apply_organization_display_names(jobs, display), ORGANIZATIONS, links, aliases)
    assert after["qidsWithMoreThanOneDisplayName"] == {}


def test_display_name_never_changes_classification(tmp_path):
    display, _ = names(tmp_path)
    records = [posting("a", "Example Jobs", organizationIri=ORG, classification="review")]
    shown = live_pipeline.apply_organization_display_names(records, display)
    assert shown[0]["classification"] == "review"
    assert {k: v for k, v in shown[0].items() if k not in {"hiringOrganization", "sourceHiringOrganization"}} == {
        k: v for k, v in records[0].items() if k != "hiringOrganization"
    }
