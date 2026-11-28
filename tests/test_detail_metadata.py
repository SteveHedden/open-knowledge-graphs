"""Qualifiers remain attached to the correct statement through RDF and HTML."""
import json
import sys
from pathlib import Path
from copy import deepcopy
from rdflib import Graph, URIRef
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import detail_metadata as details
import generate_pages as pages
import fetch_data as fetch


def binding(value, kind='uri'):
    return {'type': kind, 'value': value}


def rows():
    base = {'item': binding('http://www.wikidata.org/entity/Q123'),
            'statement': binding('http://www.wikidata.org/entity/statement/Q123-license'),
            'property': binding('http://www.wikidata.org/entity/P275'),
            'propertyLabel': binding('copyright license', 'literal'),
            'value': binding('http://www.wikidata.org/entity/Q334661'),
            'valueLabel': binding('Apache License 2.0', 'literal'),
            'rank': binding(details.WB + 'NormalRank'),
            'qualifier': binding('http://www.wikidata.org/entity/P548'),
            'qualifierLabel': binding('version type', 'literal'),
            'qualifierValue': binding('6.0', 'literal')}
    other = deepcopy(base)
    other['statement'] = binding('http://www.wikidata.org/entity/statement/Q123-other')
    other['valueLabel'] = binding('CC BY 4.0', 'literal')
    other['value'] = binding('http://www.wikidata.org/entity/Q20007257')
    for key in ['qualifier', 'qualifierLabel', 'qualifierValue']:
        del other[key]
    return [base, other, base]


def test_round_trip_scopes_multiple_licenses_and_deduplicates():
    entries = details.parse(rows())['http://www.wikidata.org/entity/Q123']
    assert len(entries) == 2
    graph = Graph(); subject = URIRef('https://openknowledgegraphs.com/resource/example/')
    details.add_to_graph(graph, subject, entries)
    restored = Graph().parse(data=graph.serialize(format='turtle'), format='turtle')
    assert details.projection(restored, subject) == entries
    html = details.render(entries)
    assert 'Apache License 2.0' in html and 'CC BY 4.0' in html
    assert html.count('version type: 6.0') == 1
    assert entries[1]['qualifiers'] == []
    assert details.parse(list(reversed(rows()))) == details.parse(rows())


def test_deprecated_excluded_preferred_does_not_erase_scoped_normal_statement():
    data = rows(); deprecated = deepcopy(data[0]); deprecated['rank'] = binding(details.WB + 'DeprecatedRank')
    deprecated['statement'] = binding('http://www.wikidata.org/entity/statement/Q123-old')
    data[1]['rank'] = binding(details.WB + 'PreferredRank')
    entries = details.parse(data + [deprecated])['http://www.wikidata.org/entity/Q123']
    assert len(entries) == 2
    assert 'Preferred statement' in details.render(entries)


def test_page_fallback_and_scoped_json_ld():
    item = {'title': 'Example', 'description': 'A reusable ontology.', 'licenses': ['Apache 2.0', 'CC BY 4.0'],
            'canonicalUrl': 'https://openknowledgegraphs.com/resource/example/',
            'homepage': 'https://example.org', 'wikidataId': 'https://www.wikidata.org/wiki/Q123'}
    html = pages.make_page(item, 'resource', 'example')
    assert 'Apache 2.0, CC BY 4.0' in html
    item['detailStatements'] = details.parse(rows())['http://www.wikidata.org/entity/Q123']
    assert json.loads(pages.make_json_ld(item, 'resource'))['license']['name'] == 'CC BY 4.0'
    html = pages.make_page(item, 'resource', 'example')
    assert html.count('<dt>Licenses</dt>') == 1
    assert 'version type: 6.0' in html


def test_identifier_relationship_and_html_safety():
    data = rows()[:1]
    data[0].update(property=binding('http://www.wikidata.org/entity/P8605'),
                   propertyLabel=binding('Catalog <ID>', 'literal'), value=binding('<bad>', 'literal'))
    entries = details.parse(data)['http://www.wikidata.org/entity/Q123']
    entries[0]['label'] = '<script>alert(1)</script>'
    html = details.render(entries)
    assert '<script>' not in html and 'Catalog &lt;ID&gt;' in html
    entries[0]['property'] = 'http://www.wikidata.org/entity/P155'
    assert '<dt>Predecessors</dt>' in details.render(entries)
    entries[0]['value'] = binding('javascript:alert(1)')
    assert 'href="javascript:' not in details.render(entries)


def test_query_is_bounded_and_requests_scope_and_identifier_types():
    query = details.query(['Q123', 'Q456'])
    assert 'VALUES ?item { wd:Q123 wd:Q456 }' in query
    for token in ['wikibase:ExternalId', 'wd:P155', 'wd:P156', 'wd:P6216', 'wikibase:timePrecision', 'DeprecatedRank']:
        assert token in query


def test_both_imports_round_trip_without_changing_flat_table_fields():
    import semantic_config
    import validate_catalog
    mappings = semantic_config.load_source_mappings()
    qid = 'http://www.wikidata.org/entity/Q123'
    for software in (False, True):
        record = fetch.ResourceRecord(qid, 'Example', description='A reusable ontology.',
                                      types={fetch.OKG.Software if software else fetch.OKG.Ontology},
                                      licenses={'http://www.wikidata.org/entity/Q334661'},
                                      detail_statements=details.parse(rows())[qid])
        graph = fetch.build_graph({qid: record}, {'http://www.wikidata.org/entity/Q334661': 'Apache 2.0'},
                                  {}, set(), {}, software, dataset_path='software' if software else 'resource',
                                  slug_registry={'Q123': 'example'})
        item = fetch.extract_items_from_graph(graph, record.types, software, mappings.projection_type_labels)[0]
        assert item['licenses'] == ['Apache 2.0']
        assert len(item['detailStatements']) == 2
        report = validate_catalog.ValidationReport()
        validate_catalog.validate_public_iris([graph], {'catalog': {'items': [item]}}, report)
        assert not report.errors


def test_date_precision_and_calendar_are_not_discarded():
    data = rows()[:1]
    data[0].update(qualifierValue=binding('2020-01-01T00:00:00Z', 'literal'),
                   precision=binding('9', 'literal'), calendar=binding('http://www.wikidata.org/entity/Q1985727'))
    entry = details.parse(data)['http://www.wikidata.org/entity/Q123'][0]
    assert details.display_value(entry['qualifiers'][0]) == '2020'
    entry['qualifiers'][0]['calendar'] = 'http://www.wikidata.org/entity/Q1985786'
    assert 'calendar or precision not supported' in details.display_value(entry['qualifiers'][0])


def test_additional_homepages_are_visible_without_duplicating_unscoped_primary_link():
    data = rows()[:1]
    data[0].update(property=binding('http://www.wikidata.org/entity/P856'),
                   value=binding('https://example.org'), valueLabel=binding('https://example.org', 'literal'))
    for name in ['qualifier', 'qualifierLabel', 'qualifierValue']:
        del data[0][name]
    extra = deepcopy(data[0]); extra['statement'] = binding('http://www.wikidata.org/entity/statement/Q123-extra')
    extra['value'] = binding('https://example.org/ontology');extra['valueLabel'] = binding('https://example.org/ontology', 'literal')
    entries = details.parse(data + [extra])['http://www.wikidata.org/entity/Q123']
    html = details.render(entries, ['https://example.org'])
    assert 'href="https://example.org/ontology"' in html
    assert 'href="https://example.org"' not in html
    assert '<dt>Official websites</dt>' in html


def test_edition_relationship_survives_import_and_renders_only_as_detail_relationship():
    import semantic_config
    qid = 'http://www.wikidata.org/entity/Q138494185'
    target = 'http://www.wikidata.org/entity/Q55118293'
    data = [{'item': binding(qid),
             'statement': binding('http://www.wikidata.org/entity/statement/Q138494185-edition'),
             'property': binding('http://www.wikidata.org/entity/P629'),
             'propertyLabel': binding('edition or translation of', 'literal'),
             'value': binding(target),
             'valueLabel': binding('Chemical Analysis Ontology', 'literal'),
             'rank': binding(details.WB + 'NormalRank')}]
    assert 'wd:P629' in details.query(['Q138494185'])
    entries = details.parse(data)[qid]
    record = fetch.ResourceRecord(qid, 'ChAMP', description='An edition of the Chemical Analysis Ontology.',
                                  types={fetch.OKG.Ontology}, homepages={'https://champ.stuchalk.domains.unf.edu/cao'},
                                  detail_statements=entries)
    mappings = semantic_config.load_source_mappings()
    graph = fetch.build_graph({qid: record}, {}, {}, set(), {}, False,
                              dataset_path='resource', slug_registry={'Q138494185': 'champ'})
    restored = Graph().parse(data=graph.serialize(format='turtle'), format='turtle')
    item = fetch.extract_items_from_graph(restored, record.types, False, mappings.projection_type_labels)[0]
    assert item['detailStatements'] == entries
    html = pages.make_page(item, 'resource', 'champ')
    assert '<dt>Edition of</dt>' in html
    assert f'href="{target}"' in html
    assert 'Chemical Analysis Ontology</a>' in html
    assert '<dt>Catalog identifiers</dt>' not in html
    ld = json.loads(pages.make_json_ld(item, 'resource'))
    assert 'identifier' not in ld  # P629 must not become a catalog identifier.
    assert any('edition or translation of' in citation['description']
               for citation in ld['mainEntityOfPage']['citation'])
    record.detail_statements = []
    baseline_graph = fetch.build_graph({qid: record}, {}, {}, set(), {}, False,
                                       dataset_path='resource', slug_registry={'Q138494185': 'champ'})
    baseline = fetch.extract_items_from_graph(baseline_graph, record.types, False, mappings.projection_type_labels)[0]
    assert {k: v for k, v in item.items() if k != 'detailStatements'} == {
        k: v for k, v in baseline.items() if k != 'detailStatements'}


def test_mit_display_preserves_imported_license_identity():
    source = rows()[0]
    source['value'] = binding('http://www.wikidata.org/entity/Q18526198')
    source['valueLabel'] = binding('Expat license', 'literal')
    for key in ('qualifier', 'qualifierLabel', 'qualifierValue'):
        source.pop(key, None)
    entry = details.parse([source])['http://www.wikidata.org/entity/Q123'][0]
    original = deepcopy(entry)
    item = {'canonicalUrl': 'https://example.org/tool/', 'licenses': ['Expat license'], 'detailStatements': [entry]}
    html = details.render([entry])
    assert '>MIT License</a>' in html
    assert 'Q18526198' in html
    ld = {}
    details.enrich_schema(ld, item, 'software')
    assert ld['license']['name'] == 'MIT License'
    assert ld['license']['sameAs'].endswith('/Q18526198')
    assert entry == original
    assert item['licenses'] == ['Expat license']
    assert details.license_display_name('Apache License 2.0') == 'Apache License 2.0'


def test_preferred_scoped_license_does_not_promote_unqualified_history():
    entries = details.parse(rows())['http://www.wikidata.org/entity/Q123']
    entries[0]['rank'] = details.WB + 'PreferredRank'
    entries[0]['qualifiers'] = [{'property': 'http://www.wikidata.org/entity/P518',
        'propertyLabel': 'applies to part', 'label': 'Example 4.6',
        'value': binding('http://www.wikidata.org/entity/Q456')}]
    item = {'title': 'Example', 'description': 'A reusable knowledge graph.',
            'canonicalUrl': 'https://openknowledgegraphs.com/resource/example/',
            'homepage': 'https://example.org', 'wikidataId': 'https://www.wikidata.org/wiki/Q123',
            'licenses': ['Apache License 2.0'], 'detailStatements': entries}
    original = deepcopy(item)
    rendered = pages.make_page(item, 'resource', 'example')
    facts = rendered.split('<dl class="detail-facts">')[1].split('</dl>')[0]
    assert 'Apache License 2.0 (applies to part: Example 4.6)' in facts
    assert 'CC BY 4.0' not in facts
    assert 'CC BY 4.0' in rendered  # Historical evidence remains in details.
    assert 'license' not in json.loads(pages.make_json_ld(item, 'resource'))
    assert item == original


def test_license_summary_rank_ties_deprecation_and_html_escaping():
    entries = details.parse(rows())['http://www.wikidata.org/entity/Q123']
    entries[0]['rank'] = details.WB + 'DeprecatedRank'
    item = {'detailStatements': entries, 'licenses': ['Do not use flat fallback']}
    assert details.license_summary_text(item) == 'CC BY 4.0'
    entries[1]['rank'] = details.WB + 'DeprecatedRank'
    assert details.license_summary_text(item) == ''
    assert details.unqualified_licenses(item) == []
    entries[0]['rank'] = details.WB + 'NormalRank'
    entries[1]['rank'] = details.WB + 'NormalRank'
    entries[0]['qualifiers'][0]['label'] = '<unsafe>'
    assert len(details.summary_licenses(item)) == 2
    item.update(title='Example', description='A reusable ontology.',
                canonicalUrl='https://openknowledgegraphs.com/resource/example/',
                homepage='https://example.org', wikidataId='https://www.wikidata.org/wiki/Q123')
    rendered = pages.make_page(item, 'resource', 'example')
    assert '<unsafe>' not in rendered and '&lt;unsafe&gt;' in rendered


def version_license_item():
    row = rows()[0]
    row.update(property=binding('http://www.wikidata.org/entity/P348'),
               propertyLabel=binding('software version identifier', 'literal'),
               value=binding('1.0.1', 'literal'), valueLabel=binding('1.0.1', 'literal'),
               qualifier=binding('http://www.wikidata.org/entity/P275'),
               qualifierLabel=binding('copyright license', 'literal'),
               qualifierValue=binding('http://www.wikidata.org/entity/Q334661'),
               qualifierValueLabel=binding('MIT License', 'literal'))
    entries = details.parse([row])['http://www.wikidata.org/entity/Q123']
    graph = Graph(); subject = URIRef('https://example.org/cocoon/')
    details.add_to_graph(graph, subject, entries)
    entries = details.projection(Graph().parse(data=graph.serialize(format='turtle'), format='turtle'), subject)
    return {'canonicalUrl': str(subject), 'title': 'Cocoon', 'latestVersion': '1.0.1',
            'description': 'Cloud computing ontology', 'homepage': 'https://example.org/',
            'wikidataId': 'https://www.wikidata.org/wiki/Q138362425',
            'detailStatements': entries,
            'latestRelease': {'statement': entries[0]['statement'], 'version': '1.0.1'}}


def test_selected_version_license_roundtrip_summary_and_schema_scope():
    item = version_license_item()
    assert details.license_summary_text(item) == 'MIT License (version: 1.0.1)'
    assert 'MIT License (version: 1.0.1)' in pages.make_page(item, 'resource', 'cocoon')
    ld = json.loads(pages.make_json_ld(item, 'resource'))
    assert 'license' not in ld  # Never imply MIT applies to all versions.
    assert 'copyright license: MIT License' in ld['mainEntityOfPage']['citation'][0]['description']
    assert '<dt>Versions</dt>' in details.render(item['detailStatements'])
    assert 'wd:P348' in details.query(['Q123'])


def test_version_license_requires_exact_unambiguous_selected_statement():
    for field, value in [('statement', 'https://example.org/other'), ('version', '1.0'),
                         ('selectionIssue', 'tied-release-candidates')]:
        item = version_license_item(); item['latestRelease'][field] = value
        assert details.license_summary_text(item) == ''
    item = version_license_item(); del item['latestRelease']
    assert details.license_summary_text(item) == ''
    item = version_license_item(); item['detailStatements'][0]['rank'] = details.WB + 'DeprecatedRank'
    assert details.license_summary_text(item) == ''


def test_selected_version_license_overrides_flat_license_without_mutation():
    item = version_license_item(); item['licenses'] = ['CC BY-NC 4.0']
    before = deepcopy(item)
    assert details.license_summary_text(item) == 'MIT License (version: 1.0.1)'
    assert details.unqualified_licenses(item) == []
    assert item == before
    item['latestRelease']['version'] = '1.0'
    assert details.license_summary_text(item) == 'CC BY-NC 4.0'


def test_query_imports_licensed_versions_but_not_unlicensed_history():
    graph = Graph().parse(data='''
        @prefix wd: <http://www.wikidata.org/entity/> .
        @prefix p: <http://www.wikidata.org/prop/> .
        @prefix ps: <http://www.wikidata.org/prop/statement/> .
        @prefix pq: <http://www.wikidata.org/prop/qualifier/> .
        @prefix wb: <http://wikiba.se/ontology#> .
        @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
        wd:P348 wb:claim p:P348; wb:statementProperty ps:P348 .
        wd:P275 wb:qualifier pq:P275; rdfs:label "copyright license"@en .
        wd:Q334661 rdfs:label "MIT License"@en .
        wd:Q123 p:P348 <urn:version:old>, <urn:version:current> .
        <urn:version:old> ps:P348 "1.0"; wb:rank wb:NormalRank .
        <urn:version:current> ps:P348 "1.0.1"; wb:rank wb:NormalRank;
            pq:P275 wd:Q334661 .
    ''', format='turtle')
    result = json.loads(graph.query(details.query(['Q123'])).serialize(format='json'))
    entries = details.parse(result['results']['bindings'])['http://www.wikidata.org/entity/Q123']
    assert len(entries) == 1
    assert entries[0]['value']['value'] == '1.0.1'
    assert entries[0]['qualifiers'][0]['label'] == 'MIT License'
