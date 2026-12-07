"""CI must reject bad inputs before regeneration or manifest sealing."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import ci_catalog
import catalog_snapshot


class CICatalogTests(unittest.TestCase):
    def test_corrupt_published_snapshot_stops_before_worktree_creation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(catalog_snapshot, 'verify_all_manifests',
                              side_effect=catalog_snapshot.SnapshotError('tampered snapshot')):
                with patch.object(ci_catalog, 'run') as run:
                    with self.assertRaisesRegex(catalog_snapshot.SnapshotError, 'tampered'):
                        ci_catalog.prepare(root / 'source', root / 'candidate', root / 'published', 'HEAD')
                    run.assert_not_called()

    def test_candidate_cannot_replace_or_live_inside_source_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for target in (root, root / 'candidate'):
                with self.subTest(target=target), patch.object(catalog_snapshot, 'verify_all_manifests') as verify:
                    with self.assertRaisesRegex(ValueError, 'outside'):
                        ci_catalog.prepare(root, target, root / 'published', 'HEAD')
                    verify.assert_not_called()

    def test_existing_destination_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / 'candidate'
            target.mkdir()
            sentinel = target / 'keep.txt'
            sentinel.write_text('keep')
            with self.assertRaisesRegex(ValueError, 'already exist'):
                ci_catalog.prepare(root / 'source', target, root / 'published', 'HEAD')
            self.assertEqual(sentinel.read_text(), 'keep')

    def test_mismatched_source_json_is_not_silently_regenerated(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'data').mkdir()
            (root / 'sources.ttl').write_bytes((ROOT / 'sources.ttl').read_bytes())
            for stem in ('ontologies', 'software'):
                (root / f'data/{stem}.ttl').write_text('')
                (root / f'data/{stem}.json').write_text(json.dumps({
                    'generatedAt': '2026-12-06T00:00:00Z',
                    'items': [{'wikidataId': 'https://www.wikidata.org/wiki/Q123',
                               'title': 'Record absent from RDF'}]
                }))
            with self.assertRaisesRegex(ValueError, 'projection mismatch'):
                ci_catalog.validate_inputs(root)


if __name__ == '__main__':
    unittest.main()
