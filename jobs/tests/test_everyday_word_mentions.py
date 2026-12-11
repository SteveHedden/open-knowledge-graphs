"""Everyday words must not produce catalog mentions.

Each of these words is a catalog title or Wikidata alias, so the matcher used
to link ordinary job text to an unrelated item. Fixture sentences are written
for these tests (modelled on posting wording); none is copied from a posting.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from catalog_mentions import build_match_index, catalog_mentions, load_policy  # noqa: E402

# (title, qid, aliases, dataset) for the catalog items behind each word.
ITEMS = [
    ("NIEM structures", "Q142387492", ["structures"], "resource"),
    ("UNIMARC Authorities Material", "Q105277312", ["material"], "resource"),
    ("Blazegraph", "Q20127748", ["Bigdata"], "software"),
    ("NIEM statistics", "Q142387470", ["statistics", "stat"], "resource"),
    ("Zazuko Blueprint", "Q141936822", ["Blueprint"], "resource"),
    ("fabric", "Q81525074", [], "software"),
    ("Ccru Glossary", "Q141437339", ["Glossary"], "resource"),
    ("Commons Ontology Library", "Q141748228", ["Commons"], "resource"),
    ("Gender Identity", "Q138494624", [], "resource"),
    ("Resource Description Framework", "Q54872", ["RDF"], "resource"),
]


@pytest.fixture(scope="module")
def index():
    ontologies = {"items": [], }
    software = {"items": []}
    page_qids = {"resource": {}, "software": {}}
    for title, qid, aliases, dataset in ITEMS:
        item = {"title": title, "wikidataId": f"https://www.wikidata.org/wiki/{qid}", "aliases": aliases}
        (software if dataset == "software" else ontologies)["items"].append(item)
        page_qids[dataset][qid] = title.lower().replace(" ", "-")
    policy = load_policy(ROOT / "catalog-mention-policy.json")
    return build_match_index(ontologies, software, page_qids,
                             {**policy, "reviewedAliases": {}, "disambiguationOverrides": {}})


def qids(index, description, title=""):
    return {m["qid"] for m in catalog_mentions({"id": "t", "title": title, "description": description}, index)}


@pytest.mark.parametrize("description, qid", [
    ("Design data structures and algorithms for our pipeline.", "Q142387492"),
    ("Enablement material and training content. Experience with RDF.", "Q105277312"),
    ("Experience with Bigdata platforms and Spark.", "Q20127748"),
    ("Strong statistics and machine learning skills.", "Q142387470"),
    ("Draft the architecture blueprint for the program.", "Q141936822"),
    ("Experience with Microsoft Fabric and Azure Synapse.", "Q81525074"),
    ("Build a business glossary for the data office.", "Q141437339"),
    ("Technical skills in the House of Commons digital team.", "Q141748228"),
])
def test_everyday_word_alone_is_not_a_catalog_mention(index, description, qid):
    assert qid not in qids(index, description)


def test_idiom_fabric_is_not_a_mention(index):
    assert "Q81525074" not in qids(index, "Technology is woven into the fabric of our business.")


@pytest.mark.parametrize("description, qid", [
    ("Experience with NIEM structures for exchange models.", "Q142387492"),
    ("Tune Blazegraph clusters.", "Q20127748"),
    ("Use the Zazuko Blueprint toolkit.", "Q141936822"),
    ("Query the NIEM statistics release.", "Q142387470"),
    ("Model patient records with the Gender Identity vocabulary.", "Q138494624"),
])
def test_full_titles_still_match(index, description, qid):
    assert qid in qids(index, description)


@pytest.mark.parametrize("description", [
    "We welcome applicants without attention to race, gender identity or age.",
    "Hiring is without regard for gender identity.",
    "We are an Equal Employment Opportunity employer, including gender identity.",
    "Race, color, sexual orientation, gender identity and national origin are all welcome.",
    "We do not discriminate on gender identity.",
])
def test_equal_opportunity_phrasings_do_not_mention_gender_identity(index, description):
    assert "Q138494624" not in qids(index, description)


def test_accenture_style_posting_keeps_only_real_mentions(index):
    description = (
        "Design data structures for our knowledge graph. Experience with enablement material. "
        "Skills in RDF."
    )
    assert qids(index, description) == {"Q54872"}


@pytest.mark.parametrize("description", [
    "Model sexual orientation and gender identity using the Gender Identity vocabulary.",
    "Experience using the Gender Identity vocabulary to model sexual orientation and gender identity data.",
    "Model race, age and sexual orientation with the Gender Identity vocabulary.",
    "Use the Gender Identity ontology to model sexual orientation and race.",
    "Use the Gender Identity schema to model sexual orientation and age.",
])
def test_explicit_gender_identity_resource_survives_related_characteristics(index, description):
    assert "Q138494624" in qids(index, description)


def test_explicit_eeo_wording_still_excludes_resource_phrase(index):
    description = "We are an equal opportunity employer regardless of Gender Identity vocabulary expertise."
    assert "Q138494624" not in qids(index, description)
