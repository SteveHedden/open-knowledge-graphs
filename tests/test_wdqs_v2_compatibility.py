"""WDQS v2 (QLever) compatibility: split queries, lexical normalization, endpoint switch."""
import importlib
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import Graph

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import detail_metadata
import fetch_data
import release_metadata

GRAPH = Graph().parse(data='''
    @prefix wd: <http://www.wikidata.org/entity/> .
    @prefix p: <http://www.wikidata.org/prop/> .
    @prefix ps: <http://www.wikidata.org/prop/statement/> .
    @prefix pq: <http://www.wikidata.org/prop/qualifier/> .
    @prefix pqv: <http://www.wikidata.org/prop/qualifier/value/> .
    @prefix pr: <http://www.wikidata.org/prop/reference/> .
    @prefix wb: <http://wikiba.se/ontology#> .
    @prefix prov: <http://www.w3.org/ns/prov#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
    @prefix v: <http://www.wikidata.org/value/> .

    wd:P275 wb:claim p:P275 ; wb:statementProperty ps:P275 ; rdfs:label "copyright license"@en .
    wd:P348 wb:claim p:P348 ; wb:statementProperty ps:P348 ; rdfs:label "software version identifier"@en .
    wd:P580 wb:qualifier pq:P580 ; wb:qualifierValue pqv:P580 ; rdfs:label "start time"@en .
    wd:P577 wb:qualifier pq:P577 ; wb:qualifierValue pqv:P577 ; rdfs:label "publication date"@en .
    wd:P3744 wb:qualifier pq:P3744 ; rdfs:label "number of subscribers"@en .
    wd:Q334661 rdfs:label "MIT License"@en .

    wd:Q1 p:P275 wd:Q1-lic, wd:Q1-plain ;
          p:P348 wd:Q1-v1, wd:Q1-v2, wd:Q1-old .
    wd:Q1-lic ps:P275 wd:Q334661 ; wb:rank wb:PreferredRank ;
        pq:P580 "2021-09-21T00:00:00Z"^^xsd:dateTime ; pqv:P580 v:t1 ;
        pq:P3744 "2580"^^xsd:decimal .
    wd:Q1-plain ps:P275 wd:Q334661 ; wb:rank wb:NormalRank .
    v:t1 wb:timeValue "2021-09-21T00:00:00Z"^^xsd:dateTime ; wb:timePrecision 11 ;
        wb:timeCalendarModel wd:Q1985727 .
    wd:Q1-v1 ps:P348 "1.0" ; wb:rank wb:NormalRank ; pq:P275 wd:Q334661 .
    wd:Q1-v2 ps:P348 "2.0" ; wb:rank wb:PreferredRank ; pq:P275 wd:Q334661 ;
        pq:P577 "2024-02-18T00:00:00Z"^^xsd:dateTime ; pqv:P577 v:t2 ;
        prov:wasDerivedFrom wd:ref1, wd:ref-empty .
    v:t2 wb:timeValue "2024-02-18T00:00:00Z"^^xsd:dateTime ; wb:timePrecision 11 ;
        wb:timeCalendarModel wd:Q1985727 .
    wd:ref1 pr:P854 <https://example.org/release> .
    wd:Q1-old ps:P348 "0.1" ; wb:rank wb:DeprecatedRank .
''', format='turtle')


def rows(query):
    return json.loads(GRAPH.query(query).serialize(format='json'))['results']['bindings']


def split_rows(queries):
    return [row for query in queries for row in rows(query)]


def canonical(value):
    return json.dumps(value, sort_keys=True)


class SplitQueriesMatchOriginal(unittest.TestCase):
    def test_release_parts_parse_like_the_single_query(self):
        scope = 'VALUES ?item { wd:Q1 }'
        original = release_metadata.candidates(rows(release_metadata.query(scope)))
        split = release_metadata.candidates(split_rows(release_metadata.queries(scope)))
        self.assertEqual(canonical(split), canonical(original))
        chosen = next(c for c in original['http://www.wikidata.org/entity/Q1'] if c['version'] == '2.0')
        self.assertIn('http://www.wikidata.org/entity/ref1', chosen['references'])  # With properties.
        self.assertIn('http://www.wikidata.org/entity/ref-empty', chosen['references'])  # So does the bare one.
        self.assertEqual(chosen['date'], '2024-02-18')

    def test_release_parts_keep_variable_predicates_out_of_optional(self):
        for query in release_metadata.queries('VALUES ?item { wd:Q1 }'):
            for block in query.split('OPTIONAL')[1:]:
                self.assertNotIn('?qualifierProperty', block)
                self.assertNotIn('?referenceProperty', block)

    def test_detail_parts_parse_like_the_single_query(self):
        original = detail_metadata.parse(rows(detail_metadata.query(['Q1'])))
        split = detail_metadata.parse(split_rows(detail_metadata.queries(['Q1'])))
        self.assertEqual(canonical(split), canonical(original))
        licence = next(e for e in original['http://www.wikidata.org/entity/Q1']
                       if e['statement'].endswith('Q1-lic'))
        self.assertEqual(licence['label'], 'MIT License')
        start = next(q for q in licence['qualifiers'] if q['property'].endswith('P580'))
        self.assertEqual(start['precision'], 11)


class LexicalNormalization(unittest.TestCase):
    def test_integral_decimals_lose_the_trailing_zero_qlever_adds(self):
        decimal = 'http://www.w3.org/2001/XMLSchema#decimal'
        bindings = [{
            'a': {'type': 'literal', 'datatype': decimal, 'value': '2580.0'},
            'b': {'type': 'literal', 'datatype': decimal, 'value': '-40.00'},
            'c': {'type': 'literal', 'datatype': decimal, 'value': '2.50'},
            'd': {'type': 'literal', 'value': '1.0'},  # Version strings are not numbers.
            'e': {'type': 'uri', 'value': 'http://www.wikidata.org/entity/Q1'},
        }]
        row = fetch_data.normalize_bindings(bindings)[0]
        self.assertEqual([row[k]['value'] for k in 'abcd'], ['2580', '-40', '2.50', '1.0'])


class EndpointSwitch(unittest.TestCase):
    def test_default_stays_on_v1_and_env_selects_v2(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('WDQS_URL', None)
            self.assertEqual(importlib.reload(fetch_data).WDQS_URL, 'https://query.wikidata.org/sparql')
            os.environ['WDQS_URL'] = ''
            self.assertEqual(importlib.reload(fetch_data).WDQS_URL, fetch_data.WDQS_V1_URL)
            os.environ['WDQS_URL'] = fetch_data.WDQS_V2_URL
            self.assertEqual(importlib.reload(fetch_data).WDQS_URL, 'https://query-next.wikidata.org/sparql')
        importlib.reload(fetch_data)

    def test_endpoint_paths_preserve_results_and_request_counts(self):
        cases = [
            (release_metadata, ('VALUES ?item { wd:Q1 }',), 4, release_metadata.candidates),
            (detail_metadata, (['Q1'],), 2, detail_metadata.parse),
        ]
        for module, args, split_count, parse in cases:
            expected = canonical(parse(rows(module.query(*args))))
            for endpoint, count in [
                (fetch_data.WDQS_V1_URL, 1),
                (fetch_data.WDQS_V1_URL + '/', 1),
                (fetch_data.WDQS_V2_URL, split_count),
                ('https://custom.example/sparql', split_count),
            ]:
                with self.subTest(module=module.__name__, endpoint=endpoint), \
                     patch.object(fetch_data, 'WDQS_URL', endpoint), \
                     patch.object(fetch_data, 'run_wdqs_query',
                                  side_effect=lambda session, query, label: rows(query)) as request, \
                     patch.object(fetch_data.time, 'sleep') as pause:
                    actual = fetch_data.run_wdqs_queries(
                        None, fetch_data.metadata_queries(module, *args), 'test')
                    self.assertEqual(canonical(parse(actual)), expected)
                    self.assertEqual(request.call_count, count)
                    self.assertEqual(pause.call_count, count - 1)

    def test_release_fetchers_use_selected_endpoint_strategy(self):
        for endpoint, count in [(fetch_data.WDQS_V1_URL, 1), (fetch_data.WDQS_V2_URL, 4)]:
            with self.subTest(endpoint=endpoint), \
                 patch.object(fetch_data, 'WDQS_URL', endpoint), \
                 patch.object(fetch_data, 'wikidata_property', side_effect=['P348', 'P577'] * 2), \
                 patch.object(fetch_data, 'run_wdqs_query', return_value=[]) as request, \
                 patch.object(fetch_data.time, 'sleep'):
                fetch_data.fetch_resource_releases(
                    None, [{'item': {'value': 'http://www.wikidata.org/entity/Q1'}}], None)
                self.assertEqual(request.call_count, count)
                request.reset_mock()
                fetch_data.fetch_software_batches(
                    None, ['Q1'], None, fetch_data.build_software_version_query, 'versions')
                self.assertEqual(request.call_count, count)

    def test_multi_part_queries_fail_as_a_whole(self):
        with patch.object(fetch_data, 'run_wdqs_query',
                          side_effect=[[{'x': {}}], fetch_data.WDQSError('timeout')]), \
             patch.object(fetch_data.time, 'sleep'):
            with self.assertRaises(fetch_data.WDQSError):
                fetch_data.run_wdqs_queries(None, ['q1', 'q2', 'q3'], 'label')


if __name__ == '__main__':
    unittest.main()
