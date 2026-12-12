"""Verified organizations independently qualify, with accurate role evidence."""
import sys
from pathlib import Path
from unittest.mock import patch
import pytest
from rdflib import Graph, URIRef, Literal
from rdflib.namespace import RDF
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import related_resources as r
import organization_recommendations as org
import generate_pages
from test_task25_related_resources import add_resource

ID = 'http://www.wikidata.org/entity/Q1455952'
REGISTRY = {ID: {'label': 'OASIS Open', 'registryUrl': 'https://openknowledgegraphs.com/organization/oasis-open/'}}

@pytest.fixture(autouse=True)
def registry():
    with patch.object(org, 'registry', return_value=REGISTRY):
        yield


def pair(graph, a, b):
    return r.score_pair(r.features_for_resource(graph,a),r.features_for_resource(graph,b),context=r.build_similarity_context((graph,)))

@pytest.mark.parametrize('role,word', list(org.ROLES.items()))
def test_same_organization_qualifies_without_topic(role,word):
    g=Graph();a=add_resource(g,'a','Q1');b=add_resource(g,'b','Q2')
    for s in (a,b):g.add((s,role,URIRef(ID)))
    assert pair(g,a,b).qualifies
    r.add_related_resources(g,'resource')
    entry=r.project_recommendations(g,a)[0]
    assert entry['reason']['text']==f'Also {word} OASIS Open'
    assert entry['reason']['code']=='shared_organization'
    assert 'supportingReasons' not in entry
    assert f'Also {word} OASIS Open' in generate_pages.related_resource_card(entry)
    r.validate_recommendations(g)
    # Stale or fabricated explanation must fail validation.
    g.remove((b,role,None))
    with pytest.raises(AssertionError):r.validate_recommendations(g)


def test_direct_relationship_first_and_eligibility():
    g=Graph();a=add_resource(g,'a','Q1',uses=['http://www.wikidata.org/entity/Q3'])
    b=add_resource(g,'b','Q2');c=add_resource(g,'c','Q3')
    for s in (a,b):g.add((s,r.OKG.developer,URIRef(ID)))
    r.add_related_resources(g,'resource')
    assert [e['canonicalUrl'] for e in r.project_recommendations(g,a)]==[str(c),str(b)]
    r.add_related_resources(g,'resource',eligible_urls={str(a),str(c)})
    assert [e['canonicalUrl'] for e in r.project_recommendations(g,a)]==[str(c)]


def test_unknown_and_committee_do_not_match_parent():
    g=Graph();a=add_resource(g,'a','Q1');b=add_resource(g,'b','Q2')
    g.add((a,r.OKG.standardsBody,URIRef(ID)))
    g.add((b,r.OKG.developer,URIRef('http://www.wikidata.org/entity/Q123115252')))
    assert not pair(g,a,b).qualifies
    g.add((a,r.OKG.developer,URIRef('http://www.wikidata.org/entity/Q123115252')))
    assert not pair(g,a,b).qualifies


def test_roles_not_conflated_and_no_double_count():
    g=Graph();a=add_resource(g,'a','Q1',uses=['http://www.wikidata.org/entity/Q2']);b=add_resource(g,'b','Q2')
    agent=URIRef('https://example.org/agent')
    g.add((agent,r.OKG.wikidataId,URIRef(ID)))
    for s in (a,b):g.add((s,r.OKG.creator,agent))
    g.add((a,r.OKG.publisher,URIRef(ID)));g.add((b,r.OKG.developer,URIRef(ID)))
    score=pair(g,a,b)
    assert 'shared_creator' not in {c.feature for c in score.components}
    assert next(c.score for c in score.components if c.feature=='shared_organization')==6
    r.add_related_resources(g,'resource')
    entry=r.project_recommendations(g,a)[0]
    assert entry['reason']['text']=='Uses'
    assert 'this resource: published by; related resource: developed by' in entry['supportingReasons'][0]['text']
    assert str(r.OKG.supportingReasons) in r.recommendation_jsonld(entry)
    r.validate_recommendations(g)


def test_deterministic_top_five_for_large_organization():
    g=Graph();subjects=[add_resource(g,f'resource-{i}','Q'+str(i+1)) for i in range(12)]
    for s in subjects:g.add((s,r.OKG.developer,URIRef(ID)))
    r.add_related_resources(g,'resource')
    first=r.project_recommendations(g,subjects[0])
    assert len(first)==5
    r.add_related_resources(g,'resource')
    assert first==r.project_recommendations(g,subjects[0])


def test_import_role_fields_preserve_semantics():
    import fetch_data as f
    mappings=f.load_source_mappings(f.SOURCES_PATH)
    for query in (f.build_type_base_query('Q324254',mappings),f.build_inclusion_base_query(('Q1',),mappings),f.build_software_base_query(('Q1',),mappings)):
        for pid,field in [('P170','creditedCreator'),('P178','developer'),('P123','publisher'),('P126','maintainer'),('P1462','standardsBody')]:
            assert f'wdt:{pid} ?{field}' in query
    row={k:{'type':'uri','value':v} for k,v in {'item':'http://www.wikidata.org/entity/Q1','standardsBody':ID,'developer':'http://www.wikidata.org/entity/Q123115252'}.items()}
    records,_,_,_=f.parse_software_rows([row],{'http://www.wikidata.org/entity/Q1':'Example'},{},{})
    record=records['http://www.wikidata.org/entity/Q1']
    assert not record.creators
    assert record.organization_roles=={'developer':{'http://www.wikidata.org/entity/Q123115252'},'standardsBody':{ID}}
    g=f.build_graph(records=records,license_labels={},creator_labels={},human_creators=set(),person_identifiers={},include_software_fields=False,dataset_path='resource',slug_registry={'Q1':'example'})
    subject=URIRef('https://openknowledgegraphs.com/resource/example/')
    assert (subject,r.OKG.standardsBody,URIRef(ID)) in g
    assert not list(g.objects(subject,r.OKG.creator))
