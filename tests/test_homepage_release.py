"""Homepage releases must not consume unpublished catalog/backend changes."""
import json
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import homepage_release as release
import catalog_snapshot as catalog
from test_catalog_snapshot import ROOT, make_catalog, finalize, write


class RollbackBaselineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.test')
        write(self.root / 'data/manifest.json', '{"generationId":"catalog-a"}')
        write(self.root / 'data/jobs/manifest.json', '{"generationId":"jobs-a"}')
        write(self.root / 'site/featured.json', 'old highlights')
        self.catalog = self.commit()
        self.git('tag', 'catalog-current')

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True).strip()

    def commit(self):
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def homepage(self):
        write(self.root / 'site/featured.json', 'today highlights including fastrdf')
        commit = self.commit()
        self.git('tag', 'homepage-current')
        return commit

    def test_catalog_without_independent_homepage(self):
        self.assertEqual(release.rollback_baseline(self.root), self.catalog)

    def test_preserves_newer_homepage_and_pins_immutable_commit(self):
        homepage = self.homepage()
        target = release.rollback_baseline(self.root)
        self.assertEqual(target, homepage)
        self.assertIn('fastrdf', self.git('show', f'{target}:site/featured.json'))
        self.git('tag', '-f', 'homepage-current', self.catalog)
        self.assertEqual(self.git('show', f'{target}:site/featured.json'),
                         'today highlights including fastrdf')

    def test_old_homepage_cannot_override_new_catalog(self):
        self.homepage()
        write(self.root / 'data/manifest.json', '{"generationId":"catalog-b"}')
        newer = self.commit()
        self.git('tag', '-f', 'catalog-current')
        self.assertEqual(release.rollback_baseline(self.root), newer)

    def test_jobs_manifest_must_also_match(self):
        write(self.root / 'data/jobs/manifest.json', '{"generationId":"jobs-b"}')
        self.homepage()
        self.assertEqual(release.rollback_baseline(self.root), self.catalog)


class LiveHomepageVerificationTests(unittest.TestCase):
    def test_rejects_old_highlights_even_when_catalog_generation_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in release.ASSETS:
                write(root / 'site' / name, 'current ' + name)
            write(root / catalog.MANIFEST_PATH, '{"generationId":"unchanged"}')
            responses = {'/': b'current index.html', '/data/manifest.json': b'{"generationId":"unchanged"}'}
            responses.update({'/' + name: ('current ' + name).encode() for name in release.ASSETS})

            def get(url, **kwargs):
                return SimpleNamespace(content=responses[url.removeprefix('https://example.test')],
                                       raise_for_status=lambda: None)

            with patch('requests.get', side_effect=get), patch('time.sleep'):
                # Historical catalog releases without a homepage sidecar work too.
                release.verify_live(root, 'https://example.test')
                responses['/featured.json'] = b'yesterday highlights'
                with self.assertRaisesRegex(ValueError, 'featured.json'):
                    release.verify_live(root, 'https://example.test')


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = {'reviewedOn': '2026-12-05', 'resources': [{'qid': f'Q{i}'} for i in range(1, 6)],
                       'software': [{'qid': f'Q{i}'} for i in range(6, 11)]}
        for kind, filename in [('resources', 'ontologies'), ('software', 'software')]:
            write(self.root / f'data/{filename}.json', json.dumps({'items': [
                {'wikidataId': 'http://www.wikidata.org/entity/' + e['qid']} for e in self.config[kind]]}))

    def validate(self):
        write(self.root / 'site/featured.json', json.dumps(self.config))
        return release.validate_selection(self.root, self.root)

    def test_known_ids_and_badges_are_accepted_in_editorial_order(self):
        self.config['software'].reverse()
        self.config['software'][0]['badge'] = 'metadata'
        self.assertEqual(self.validate(), self.config)

    def test_each_badge_is_unique_per_column(self):
        for kind in ('resources', 'software'):
            self.config[kind][0]['badge'] = 'metadata'
        self.assertEqual(self.validate(), self.config)
        for kind in ('resources', 'software'):
            self.config[kind][1]['badge'] = 'metadata'
            with self.assertRaisesRegex(ValueError, 'at most once'):
                self.validate()
            self.config[kind][1].pop('badge')

    def test_unknown_duplicate_wrong_catalog_or_badge_rejected(self):
        for entry in [{'qid': 'Q999'}, {'qid': 'Q2'}, {'qid': 'Q6'}, {'qid': 'Q1', 'badge': 'sponsored'}]:
            with self.subTest(entry=entry):
                self.config['resources'][0] = entry
                with self.assertRaises(ValueError):
                    self.validate()


class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.baseline, self.source, self.dest = (self.root / p for p in ('baseline', 'source', 'candidate'))
        make_catalog(self.baseline)
        for name in catalog.STAGING_SUPPORT_FILES:
            target = self.baseline / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target)
        for name in release.ASSETS:
            if not (self.baseline / 'site' / name).exists():
                write(self.baseline / 'site' / name, '{}')
        finalize(self.baseline)
        subprocess.run(['git', 'init', '-q', str(self.baseline)], check=True)
        subprocess.run(['git', 'add', '.'], cwd=self.baseline, check=True)
        write(self.source / 'site/index.html', '<link href="./style.css"><script src="./app.js"></script><script src="./contribute.js"></script>')
        write(self.source / 'site/style.css', 'body {color: black}')
        write(self.source / 'site/app.js', '// homepage')
        write(self.source / 'site/contribute.js', '// contribution form')
        write(self.source / 'site/featured.json', '{}')
        # Use the same real manifest verifier for this synthetic baseline,
        # which intentionally has no executable scripts checkout.
        self.verify = patch.object(release, 'verify_baseline', catalog.verify_all_manifests)
        self.verify.start()
        self.addCleanup(self.verify.stop)
        self.selection = patch.object(release, 'validate_selection')
        self.selection.start()
        self.addCleanup(self.selection.stop)

    def test_unpublished_backend_data_and_detail_pages_never_enter_release(self):
        write(self.source / 'scripts/detail_metadata.py', 'raise Exception("unreleased")')
        write(self.source / 'data/software.json', 'unpublished broken data')
        write(self.source / 'site/software/example/index.html', 'unpublished detail page')
        before = release.protected(self.baseline)
        result = release.stage(self.source, self.baseline, self.dest)
        self.assertEqual(release.protected(self.dest), before)
        self.assertEqual(result['generationId'], catalog.read_manifest(self.baseline)['generationId'])
        self.assertEqual((self.dest / catalog.MANIFEST_PATH).read_bytes(), (self.baseline / catalog.MANIFEST_PATH).read_bytes())
        catalog.verify_all_manifests(self.dest)
        self.assertIn('?v=', (self.dest / 'site/index.html').read_text())
        self.assertEqual((self.dest / 'site/app.js').read_text(), '// homepage')
        self.assertEqual((self.dest / 'site/contribute.js').read_text(), '// contribution form')

    def test_new_about_page_is_verified_without_changing_catalog(self):
        write(self.source / 'site/about.html', '<h1>About OKG</h1>')
        release.stage(self.source, self.baseline, self.dest)
        self.assertEqual((self.dest / catalog.MANIFEST_PATH).read_bytes(),
                         (self.baseline / catalog.MANIFEST_PATH).read_bytes())
        catalog.verify_all_manifests(self.dest)
        write(self.dest / 'site/about.html', 'tampered')
        with self.assertRaises(catalog.SnapshotError):
            catalog.verify_all_manifests(self.dest)

    def test_social_image_is_verified_without_changing_catalog(self):
        write(self.source / 'site/og-image.png', 'new social image')
        release.stage(self.source, self.baseline, self.dest)
        self.assertEqual((self.dest / catalog.MANIFEST_PATH).read_bytes(),
                         (self.baseline / catalog.MANIFEST_PATH).read_bytes())
        catalog.verify_all_manifests(self.dest)
        write(self.dest / 'site/og-image.png', 'tampered')
        with self.assertRaises(catalog.SnapshotError):
            catalog.verify_all_manifests(self.dest)

    def test_overlay_cannot_hide_catalog_or_homepage_corruption(self):
        release.stage(self.source, self.baseline, self.dest)
        for name in ('data/software.json', 'site/app.js'):
            target = self.dest / name
            original = target.read_bytes()
            target.write_text('corrupt')
            with self.assertRaises((catalog.SnapshotError, ValueError)):
                catalog.verify_all_manifests(self.dest)
            target.write_bytes(original)
        overlay_path = self.dest / catalog.HOMEPAGE_MANIFEST_PATH
        overlay = json.loads(overlay_path.read_text())
        overlay['artifacts'][0]['path'] = 'data/software.json'
        overlay_path.write_text(json.dumps(overlay))
        with self.assertRaises(catalog.SnapshotError):
            catalog.verify_all_manifests(self.dest)

    def test_repeated_homepage_release_keeps_catalog_and_full_reseal_removes_overlay(self):
        release.stage(self.source, self.baseline, self.dest)
        subprocess.run(['git', 'init', '-q', str(self.dest)], check=True)
        subprocess.run(['git', 'add', '.'], cwd=self.dest, check=True)
        next_dest = self.root / 'next'
        write(self.source / 'site/app.js', '// next homepage')
        release.stage(self.source, self.dest, next_dest)
        self.assertEqual((next_dest / catalog.MANIFEST_PATH).read_bytes(), (self.baseline / catalog.MANIFEST_PATH).read_bytes())
        catalog.verify_all_manifests(next_dest)
        catalog.write_manifest(next_dest, catalog.utc_now(), catalog.read_manifest(next_dest)['sourceRetrievedAt'])
        self.assertFalse((next_dest / catalog.HOMEPAGE_MANIFEST_PATH).exists())
        catalog.verify_all_manifests(next_dest)

    def test_workflow_has_no_api_or_catalog_generation_mutations(self):
        workflow = (ROOT / '.github/workflows/publish-homepage.yml').read_text()
        for forbidden in ('vectors:ensure', 'vectors:verify', 'CLOUDFLARE_API_TOKEN', 'advance-success', 'run deploy', 'deploy_api'):
            self.assertNotIn(forbidden, workflow)
        self.assertIn('homepage-current', workflow)
        self.assertIn('git push --atomic', workflow)
        self.assertIn('homepage-rollback', workflow)

    def test_corrupt_live_baseline_is_rejected_before_staging(self):
        write(self.baseline / 'data/software.json', '{}')
        with self.assertRaises(catalog.SnapshotError):
            release.stage(self.source, self.baseline, self.dest)
        self.assertFalse(self.dest.exists())

    def test_symlink_overlay_is_rejected(self):
        (self.source / 'site/app.js').unlink()
        (self.source / 'site/app.js').symlink_to(self.baseline / 'site/app.js')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            release.stage(self.source, self.baseline, self.dest)

    def test_private_archived_material_is_not_republished(self):
        write(self.baseline / 'data/classification-evidence/private.json', '{"private": true}')
        release.stage(self.source, self.baseline, self.dest)
        self.assertFalse((self.dest / 'data/classification-evidence').exists())


if __name__ == '__main__':
    unittest.main()


ACTION = ROOT / ".github/actions/deploy-pages-with-retry"

class RetryTests(unittest.TestCase):
    def test_only_terminal_service_failure_is_retryable(self):
        script = r'''
const assert = require('node:assert/strict');
const retry = require(process.argv[1]);
(async () => {
 const context = {repo:{owner:'owner',repo:'repo'},sha:'trigger-sha'};
 const core = {info(){},warning(){}};
 for (const status of ['deployment_failed','deployment_content_failed','succeed','queued','in_progress','',undefined]) {
  const github = {request:async (route,args) => {
   assert.equal(route,'GET /repos/{owner}/{repo}/pages/deployments/{pages_deployment_id}');
   assert.deepEqual(args,{owner:'owner',repo:'repo',pages_deployment_id:'trigger-sha'});
   return {data:{status}};
  }};
  assert.equal(await retry({github,context,core}),status==='deployment_failed');
 }
 for (const status of [403,404,429,500]) {
  const github={request:async()=>{throw {status};}};
  assert.equal(await retry({github,context,core}),false);
 }
})().catch(e=>{console.error(e);process.exit(1)});
'''
        subprocess.run(['node','-e',script,str(ACTION/'retry-status.cjs')],check=True)

