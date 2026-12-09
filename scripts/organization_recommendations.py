"""Role-preserving support from exact, curated organization identities.

Unknown identities are retained by ingestion but do not affect recommendations.
The registry is an identity allowlist, not a source of inferred resource claims.
"""
from functools import lru_cache
from pathlib import Path
import re

from rdflib import Graph, Namespace, URIRef
from rdflib.namespace import RDF, OWL, RDFS
from semantic_config import OKG

SCHEMA = Namespace('https://schema.org/')
ROLES = {
    OKG.creditedCreator: 'created by',
    OKG.developer: 'developed by',
    OKG.publisher: 'published by',
    OKG.maintainer: 'maintained by',
    OKG.standardsBody: 'standardized by',
}


def identity(value):
    match = re.fullmatch(r'https?://(?:www\.)?wikidata\.org/(?:entity/|wiki/)(Q\d+)', str(value))
    return 'http://www.wikidata.org/entity/' + match[1] if match else None


@lru_cache(maxsize=1)
def registry():
    path = Path(__file__).resolve().parents[1] / 'organizations.ttl'
    graph = Graph().parse(path)
    result = {}
    for subject in sorted(set(graph.subjects(RDF.type, OKG.Organization)), key=str):
        label = graph.value(subject, SCHEMA.name) or graph.value(subject, RDFS.label)
        if not label:
            continue
        for value in graph.objects(subject, OWL.sameAs):
            key = identity(value)
            if key:
                result.setdefault(key, {'label': str(label), 'registryUrl': str(subject)})
    return result


def relationships(graph, subject):
    """Only explicit role triples count; legacy creator merges several roles."""
    known = registry()
    result = {}
    for predicate in ROLES:
        for value in sorted(graph.objects(subject, predicate), key=str):
            key = identity(value)
            if key in known:
                result.setdefault(key, []).append((subject, predicate, value))
    return result


def support(graph, pair):
    components = [c for c in pair.components if c.feature == 'shared_organization']
    if not pair.qualifies or not components:
        return []
    left = relationships(graph, URIRef(pair.subject))
    right = relationships(graph, URIRef(pair.candidate))
    result = []
    for key in components[0].evidence:
        # One bounded score overall; one deterministic explanation per organization.
        a, b = left[key][0], right[key][0]
        common = sorted({t[1] for t in left[key]} & {t[1] for t in right[key]}, key=str)
        if common:
            a = next(t for t in left[key] if t[1] == common[0])
            b = next(t for t in right[key] if t[1] == common[0])
        name = registry()[key]['label']
        text = (f'Also {ROLES[b[1]]} {name}' if a[1] == b[1] else
                f'Shared organization: {name} (this resource: {ROLES[a[1]]}; related resource: {ROLES[b[1]]})')
        result.append({'code': 'shared_organization', 'organization': key,
                       'registryUrl': registry()[key]['registryUrl'], 'text': text,
                       'path': [dict(zip(('subject', 'predicate', 'object'), map(str, t))) for t in (a, b)]})
    return result
