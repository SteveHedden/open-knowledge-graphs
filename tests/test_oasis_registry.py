"""OASIS recommendation evidence resolves through the maintained registry."""
import sys
from pathlib import Path

from rdflib import Graph, URIRef

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import organization_recommendations as org
import related_resources as related
from test_task25_related_resources import add_resource


def test_oasis_standards_recommendations_use_real_registry():
    org.registry.cache_clear()
    oasis = URIRef('http://www.wikidata.org/entity/Q1455952')
    assert org.registry()[str(oasis)]['label'] == 'OASIS Open'
    graph = Graph()
    left = add_resource(graph, 'example-standard-a', 'Q1')
    right = add_resource(graph, 'example-standard-b', 'Q2')
    for subject in (left, right):
        graph.add((subject, related.OKG.standardsBody, oasis))
    related.add_related_resources(graph, 'resource')
    entry, = related.project_recommendations(graph, left)
    assert entry['canonicalUrl'] == str(right)
    assert entry['reason']['text'] == 'Also standardized by OASIS Open'
    related.validate_recommendations(graph)
    # The separate TAC committee is not silently treated as its parent.
    graph.remove((right, related.OKG.standardsBody, oasis))
    graph.add((right, related.OKG.developer,
               URIRef('http://www.wikidata.org/entity/Q123115252')))
    related.add_related_resources(graph, 'resource')
    assert not related.project_recommendations(graph, left)
