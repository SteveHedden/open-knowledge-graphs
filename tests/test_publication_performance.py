"""Reuse must preserve invalidation, admission and caller isolation."""
from copy import deepcopy
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shared_tags as tags
import generate_pages as pages
import dataset_snapshots as datasets


class VocabularyCacheTests(unittest.TestCase):
    def test_each_input_invalidates_even_with_unchanged_mtime(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in tags.VOCABULARY_INPUTS:
                p = root/name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text('first')
            tags._VOCABULARY_CACHE.clear()
            with patch.object(tags, '_build_vocabulary', return_value=({'term': {'aliases': ['original']}}, 'version')) as build:
                result = tags.load_vocabulary(root)
                result[0]['term']['aliases'].append('caller mutation')
                self.assertEqual(tags.load_vocabulary(root)[0]['term']['aliases'], ['original'])
                self.assertEqual(build.call_count, 1)
                for index, name in enumerate(tags.VOCABULARY_INPUTS, 2):
                    p = root/name
                    stamp = p.stat()
                    p.write_text('other')
                    os.utime(p, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                    tags.load_vocabulary(root)
                    self.assertEqual(build.call_count, index)
                (root/tags.VOCABULARY_INPUTS[-1]).unlink()
                tags.load_vocabulary(root)
                self.assertEqual(build.call_count, len(tags.VOCABULARY_INPUTS)+2)
                self.assertLessEqual(len(tags._VOCABULARY_CACHE), 2)

    def test_overrides_invalidate_and_cannot_be_mutated_by_callers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            p = root/'curation/tag-decisions.ttl'
            p.parent.mkdir()
            p.write_text('')
            with patch.object(tags, '_parse_overrides', return_value={('s','t'): {'reviewState':'reviewed'}}) as parse:
                tags._OVERRIDES_CACHE.clear()
                value = tags.load_overrides(root)
                value[('s','t')]['reviewState'] = 'rejected'
                self.assertEqual(tags.load_overrides(root)[('s','t')]['reviewState'], 'reviewed')
                self.assertEqual(parse.call_count, 1)
                p.write_text('# changed content')
                tags.load_overrides(root)
                self.assertEqual(parse.call_count, 2)


class PublicationReuseTests(unittest.TestCase):
    def test_membership_reuse_requires_assembly_and_exact_qid_slug_mapping(self):
        current = {'resource': {'Q1':'one'}, 'software': {}, 'homepageHealth': {'x':{}}}
        destination = {'resource': {'Q1':'one'}, 'software': {}}
        self.assertTrue(pages.membership_projection_needed(current, destination))
        self.assertFalse(pages.membership_projection_needed(current, destination, True))
        for changed in ({'Q1':'renamed'}, {'Q2':'one'}, {}, {'Q1':'one','Q2':'two'}):
            self.assertTrue(pages.membership_projection_needed(current, {**destination,'resource':changed}, True))

    def test_failure_backoff_never_admits_new_or_changed_urls(self):
        today = pages.datetime.now(pages.timezone.utc).date().isoformat()
        health = {'https://old.test': {'status':'unavailable','checkedAt':today}}
        self.assertFalse(pages.admission_check_due({'homepage':'https://old.test'}, health))
        self.assertTrue(pages.admission_check_due({'homepage':'https://new.test'}, health))
        self.assertTrue(pages.admission_check_due({'documentation':['https://old.test','https://fallback.test']}, health))
        health['https://old.test']['checkedAt'] = '2000-01-01'
        self.assertTrue(pages.admission_check_due({'homepage':'https://old.test'}, health))

    def test_failure_retry_intervals_are_bounded_and_success_resets_them(self):
        today = pages.date(2026,12,11)
        for count, days in ((1,7),(2,14),(3,28),(1000,28)):
            from datetime import timedelta
            row = {'status':'unavailable','consecutiveFailures':count}
            self.assertFalse(pages.homepage_check_due({**row,'checkedAt':(today-timedelta(days=days-1)).isoformat()},today))
            self.assertTrue(pages.homepage_check_due({**row,'checkedAt':(today-timedelta(days=days)).isoformat()},today))
        self.assertTrue(pages.homepage_check_due({'status':'available','consecutiveFailures':3,'checkedAt':'2026-12-04'},today))

    def test_page_digest_ignores_homepage_api_and_workflow_but_tracks_renderer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = ['scripts/generate_pages.py','site/detail-analytics.js','site/featured.json','api/src/index.js','.github/workflows/validate.yml']
            for name in paths:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('before')
            subprocess.run(['git','init','-q',str(root)],check=True)
            subprocess.run(['git','-C',str(root),'add','.'],check=True)
            first=datasets.page_code_digest(root)
            for name in paths[2:]:
                (root/name).write_text('after')
                self.assertEqual(datasets.page_code_digest(root),first)
            (root/paths[0]).write_text('after')
            self.assertNotEqual(datasets.page_code_digest(root),first)
