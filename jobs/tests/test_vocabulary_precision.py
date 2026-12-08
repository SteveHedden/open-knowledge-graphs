"""Plural terms and two false-positive guards.

Fixture sentences are written for these tests; none is copied from a posting.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from catalog_mentions import build_match_index, catalog_mentions, load_policy  # noqa: E402
from classifier import classify, find_evidence, load_match_terms  # noqa: E402
from rdf_context import analyze_rdf  # noqa: E402


@pytest.fixture(scope="module")
def terms():
    return load_match_terms(ROOT / "vocabularies" / "kg-jobs.ttl")


@pytest.fixture(scope="module")
def mention_index():
    fixture = json.loads((ROOT / "tests/fixtures/catalog-mentions.json").read_text())
    return build_match_index(fixture["ontologies"], fixture["software"], fixture["pageQids"],
                             load_policy(ROOT / "catalog-mention-policy.json"))


def labels(evidence, strength=None):
    return {e.concept_label for e in evidence if not e.negated and (strength is None or e.strength == strength)}


# --- Plurals -----------------------------------------------------------------

@pytest.mark.parametrize("record, concept, result", [
    ({"title": "Research Intern, Knowledge Graphs and Data Integration"}, "Knowledge Graph", "qualified"),
    ({"description": "You will maintain our knowledge graphs."}, "Knowledge Graph", "qualified"),
    ({"title": "Ontologists (two openings)"}, "Ontologist", "qualified"),
    ({"description": "Work with graph databases and taxonomists."}, "Graph Database", "review"),
])
def test_plural_forms_match(record, concept, result, terms):
    evidence = find_evidence(record, terms)
    assert concept in labels(evidence)
    assert classify(evidence) == result


# --- OWL needs corroboration --------------------------------------------------

@pytest.mark.parametrize("description", [
    "Join OWL's community outreach program as a coordinator.",
    "The OWL team coordinates volunteer placements.",
])
def test_bare_owl_acronym_does_not_qualify(description, terms):
    evidence = find_evidence({"description": description}, terms)
    owl = [e for e in evidence if e.concept_label == "OWL"]
    assert owl and all(e.strength == "contextual" for e in owl)
    assert classify(evidence) == "not_match"


@pytest.mark.parametrize("description, result", [
    ("Model the domain in OWL and run entity resolution.", "qualified"),
    ("Experience with OWL and SPARQL.", "qualified"),
    ("Experience with OWL (Web Ontology Language).", "qualified"),
])
def test_corroborated_owl_stays_strong(description, result, terms):
    evidence = find_evidence({"description": description}, terms)
    assert any(e.concept_label == "OWL" and e.strength == "strong" for e in evidence)
    assert classify(evidence) == result


def test_negated_corroboration_does_not_count(terms):
    evidence = find_evidence({"description": "Coordinate OWL volunteers. No entity resolution work involved."}, terms)
    assert all(e.strength == "contextual" for e in evidence if e.concept_label == "OWL")
    assert classify(evidence) == "not_match"


# --- RDF as refuse-derived fuel ----------------------------------------------

@pytest.mark.parametrize("description", [
    "Operate the SRF/RDF production line at the recycling plant.",
    "Oversee refuse-derived fuel (RDF) quality checks.",
    "Manage RDF (refuse-derived fuel) shipments to cement kilns.",
    "Waste-to-energy plant: monitor RDF moisture content.",
])
def test_fuel_rdf_is_not_kg_evidence(description, terms, mention_index):
    record = {"title": "Plant Operator", "description": description}
    assert [d["sense"] for d in analyze_rdf(record) if d["field"] == "description"] == ["fuel"]
    evidence = find_evidence(record, terms)
    assert "RDF" not in labels(evidence)
    assert classify(evidence) == "not_match"
    assert not any(m["qid"] == "Q54872" for m in catalog_mentions(record, mention_index))


def test_semantic_rdf_in_a_fuel_record_is_kept(terms):
    record = {"description": "Our plant produces SRF. Separately, build RDF pipelines queried with SPARQL."}
    senses = [d["sense"] for d in analyze_rdf(record)]
    assert senses == ["semantic"]
    assert "RDF" in labels(find_evidence(record, terms), "strong")


def test_records_without_fuel_or_robotics_are_unaffected(terms):
    record = {"description": "Experience with RDF."}
    assert analyze_rdf(record) == []
    assert "RDF" in labels(find_evidence(record, terms), "strong")


def test_fuel_wording_elsewhere_leaves_other_rdf_strong(terms):
    record = {"title": "Data Engineer", "description": "Client sectors include SRF recycling.\nExperience with RDF."}
    assert [d["sense"] for d in analyze_rdf(record)] == ["semantic"]
    assert "RDF" in labels(find_evidence(record, terms), "strong")
