"""Private records must not cross any public artifact boundary."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import catalog_snapshot as catalog
import classification_review as review
import dataset_snapshots as snapshots
import publication_privacy as privacy
import shared_tags as tags
from test_dataset_snapshots import fixture


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / 'root'
        fixture(self.root)

    def add_private_files(self):
        paths = ['data/classification-backlog.json', 'data/classification-evidence/resource/private.json',
                 'data/classification-contexts/resource/private.json', 'data/classification-history/resource.ttl',
                 'curation/classification-reviews/resource/private.json']
        for rel in paths:
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('private reviewer and notes')
        return paths

    def test_local_private_files_are_excluded_from_website_export(self):
        private = self.add_private_files()
        exported = catalog.deployed_files(self.root)
        self.assertTrue(set(exported).isdisjoint(private))
        self.assertIn('data/ontologies.ttl', exported)

    def test_new_dataset_bundle_contains_no_review_records_or_source_audit(self):
        self.add_private_files()
        p = self.root / 'build/related-resources.json'
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('{"private":"notes"}')
        dest = self.base / 'bundle'
        manifest = snapshots.bundle(self.root, 'resource', dest, 'test')
        self.assertEqual(manifest['schemaVersion'], 2)
        self.assertFalse(any(privacy.is_private_path(p) for p in manifest['files']))
        self.assertNotIn('source-audit.json', manifest['files'])

    def test_legacy_snapshot_verifies_but_does_not_restore_private_files(self):
        dest = self.base / 'legacy'
        manifest = snapshots.bundle(self.root, 'resource', dest, 'test')
        rel = 'data/classification-evidence/resource/private.json'
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('{"private":"notes"}')
        manifest['schemaVersion'] = 1
        manifest['files'][rel] = catalog.sha256_file(p)
        manifest.pop('snapshotId')
        manifest['snapshotId'] = tags.digest(manifest)
        tags.write_json(dest / 'snapshot.json', manifest)
        snapshots.verify(dest, 'resource')
        target = self.base / 'hydrated'
        snapshots.copy_dataset(dest, target, 'resource')
        self.assertTrue((target / 'data/ontologies.ttl').exists())
        self.assertFalse((target / rel).exists())

    def test_correction_fingerprints_survive_without_private_history(self):
        values = {'decision': {'owner': 'owner', 'target': 'target', 'fields': {'description': 'original text'}, 'semantics': 'semantics'}}
        review.save_bindings(self.root, 'resource', values)
        shutil.rmtree(self.root / 'data/classification-history')
        saved = review.correction_bindings(self.root, 'resource')['decision']
        self.assertNotIn('fields', saved)
        self.assertEqual(saved['fieldHashes']['description'], tags.digest('original text'))
        self.assertNotEqual(saved['fieldHashes']['description'], tags.digest('changed text'))
        self.assertNotIn('original text', (self.root / 'curation/correction-state/resource.json').read_text())

    def test_v2_snapshot_rejects_injected_private_files(self):
        dest = self.base / 'bundle'
        manifest = snapshots.bundle(self.root, 'resource', dest, 'test')
        rel = 'data/classification-evidence/resource/private.json'
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('{}')
        manifest['files'][rel] = catalog.sha256_file(p)
        manifest.pop('snapshotId')
        manifest['snapshotId'] = tags.digest(manifest)
        tags.write_json(dest / 'snapshot.json', manifest)
        with self.assertRaisesRegex(ValueError, 'ownership boundary'):
            snapshots.verify(dest, 'resource')
