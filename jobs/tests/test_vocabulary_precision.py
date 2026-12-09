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
    fixture["ontologies"]["items"].append({
        "title": "Web Ontology Language",
        "wikidataId": "https://www.wikidata.org/wiki/Q826165",
        "aliases": ["OWL"],
    })
    fixture["pageQids"]["resource"]["Q826165"] = "web-ontology-language"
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


@pytest.mark.parametrize("description, linked", [
    ("Wohnort in der Region Büren/OWL ist erwünscht.", False),
    ("The OWL team coordinates volunteer placements.", False),
    ("Coordinate OWL volunteers. No entity resolution work involved.", False),
    ("OWL plant operations: oversee refuse-derived fuel (RDF) quality checks.", False),
    ("Model the domain in OWL and run entity resolution.", True),
    ("Experience with OWL and SPARQL.", True),
    ("Experience with OWL (Web Ontology Language).", True),
    ("Experience with Web Ontology Language.", True),
])
def test_owl_catalog_link_requires_corroboration(description, linked, mention_index):
    record = {"description": description}
    original = dict(record)
    mentions = catalog_mentions(record, mention_index)
    assert any(m["qid"] == "Q826165" for m in mentions) == linked
    assert record == original


def test_owl_catalog_corroboration_uses_projected_text(mention_index):
    record = {"title": "OWL coordinator", "description": "Company boilerplate: knowledge graphs."}
    assert any(m["qid"] == "Q826165" for m in catalog_mentions(record, mention_index))
    projected = {**record, "description": ""}
    assert not any(m["qid"] == "Q826165" for m in catalog_mentions(record, mention_index, projected))


def test_owl_catalog_corroboration_can_come_from_another_field(mention_index):
    record = {"title": "OWL engineer", "qualifications": "Experience with SPARQL."}
    assert any(m["qid"] == "Q826165" for m in catalog_mentions(record, mention_index))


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


# --- "Ontology" in the job title -------------------------------------------------

@pytest.mark.parametrize("title", [
    "Manager, Ontology and Data Modeling",
    "Head of Ontology - Platform",
    "Data Engineer, Ontologies",
    "Sr. Program Manager, Ontology",
])
def test_ontology_in_the_title_qualifies(title, terms):
    evidence = find_evidence({"title": title}, terms)
    assert "Ontology Development" in labels(evidence, "strong")
    assert classify(evidence) == "qualified"


@pytest.mark.parametrize("field, text", [
    ("description", "Build Foundry pipelines and configure Ontology objects in Workshop."),
    ("description", "Our platform keeps an ontology of the worker, the job and the client."),
    ("qualifications", "Familiarity with ontologies is a plus."),
    ("responsibilities", "Maintain the product ontology used by the sales team."),
])
def test_ontology_outside_the_title_is_not_evidence(field, text, terms):
    evidence = find_evidence({"title": "Account Executive", field: text}, terms)
    assert "Ontology Development" not in labels(evidence)
    assert classify(evidence) == "not_match"


def test_title_scoped_terms_skip_other_fields_but_keep_existing_terms(terms):
    record = {"title": "Data Engineer", "description": "Experience as an Ontology Engineer with SPARQL."}
    found = labels(find_evidence(record, terms))
    assert "Ontology Development" not in found
    assert "Ontology Engineer" in found


def test_ontology_inside_longer_words_is_not_matched(terms):
    evidence = find_evidence({"title": "Ontological Research Fellow, Philosophy"}, terms)
    assert "Ontology Development" not in labels(evidence)


def test_unknown_match_field_is_rejected(tmp_path):
    vocab = (ROOT / "vocabularies" / "kg-jobs.ttl").read_text()
    vocab = vocab.replace('kgjobs:matchField "title"', 'kgjobs:matchField "summary"', 1)
    path = tmp_path / "kg-jobs.ttl"
    path.write_text(vocab)
    with pytest.raises(ValueError, match="matchField"):
        load_match_terms(path)


def test_ontology_title_corroborates_owl_for_catalog_links(mention_index):
    record = {"title": "Ontology Architect", "description": "Experience with OWL."}
    assert any(m["qid"] == "Q826165" for m in catalog_mentions(record, mention_index))
