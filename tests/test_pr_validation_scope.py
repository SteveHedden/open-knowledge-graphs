"""Guard the fast path's trust boundary and rename handling."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('scope', ROOT / 'scripts/pr_validation_scope.py')
scope = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scope)


class ScopeTests(unittest.TestCase):
    def test_matcher_and_regressions_are_scoped(self):
        self.assertTrue(scope.mentions_only(scope.MENTION_PATHS))

    def test_unknown_empty_and_mixed_changes_require_full_validation(self):
        for extra in ('scripts/pr_validation_scope.py', '.github/workflows/validate.yml',
                      'sources.ttl', 'jobs/scripts/live_pipeline.py', 'data/jobs/jobs.json',
                      'requirements.txt', 'api/src/index.js', 'site/app.js'):
            self.assertFalse(scope.mentions_only(['jobs/scripts/catalog_mentions.py', extra]))
        self.assertFalse(scope.mentions_only([]))

    def test_rename_from_unreviewed_path_requires_full_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                return subprocess.check_output(['git', '-C', temp, *args], stderr=subprocess.DEVNULL)
            git('init'); git('config', 'user.name', 'Test'); git('config', 'user.email', 'test@example.com')
            (root / 'unreviewed.py').write_text('test\n')
            git('add', '.'); git('commit', '-m', 'base')
            base = git('rev-parse', 'HEAD').decode().strip()
            destination = root / 'jobs/scripts/catalog_mentions.py'
            destination.parent.mkdir(parents=True)
            (root / 'unreviewed.py').rename(destination)
            git('add', '.'); git('commit', '-m', 'rename')
            paths = scope.changed_paths(root, base)
            self.assertIn('unreviewed.py', paths)
            self.assertFalse(scope.mentions_only(paths))

    def test_workflow_uses_base_policy_and_full_non_pr_runs(self):
        import yaml
        workflow = yaml.safe_load((ROOT / '.github/workflows/validate.yml').read_text())
        triggers = workflow.get('on', workflow.get(True))
        self.assertIn('schedule', triggers)
        self.assertIn('workflow_dispatch', triggers)
        steps = {s['name']: s for s in workflow['jobs']['validate']['steps']}
        classification = steps['Classify catalog-mention changes using the base branch policy']['run']
        self.assertIn('$BASE_SHA:scripts/pr_validation_scope.py', classification)
        self.assertIn('"$EVENT_NAME" = "pull_request"', classification)
        self.assertIn('mentions_only=false', classification)
        self.assertEqual(steps['Run complete jobs suite for catalog-mention changes']['run'],
                         'python -m pytest jobs/tests -q --durations=10')
        self.assertIn("mentions_only != 'true'", steps['Pin and verify published snapshot; build offline CI candidate']['if'])
        self.assertNotIn('if', steps['Reject tracked private working records'])
