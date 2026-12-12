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
        # Match the existing workflow contract tests without an optional YAML
        # parser: these assertions guard specific commands and conditions.
        workflow = (ROOT / '.github/workflows/validate.yml').read_text()
        triggers = workflow.split('\non:\n', 1)[1].split('\npermissions:', 1)[0]
        self.assertIn('  schedule:\n', triggers)
        self.assertIn('  workflow_dispatch:\n', triggers)
        self.assertIn('fetch-depth: 1', workflow)
        self.assertIn('git fetch --no-tags --depth=1 origin', workflow)
        self.assertIn('refs/tags/catalog-current:refs/tags/catalog-current', workflow)

        def step(name):
            return workflow.split('      - name: ' + name + '\n', 1)[1].split(
                '\n      - name:', 1
            )[0]

        classification = step('Classify catalog-mention changes using the base branch policy')
        self.assertIn('$BASE_SHA:scripts/pr_validation_scope.py', classification)
        self.assertIn('"$EVENT_NAME" = "pull_request"', classification)
        self.assertIn('mentions_only=false', classification)
        self.assertIn('        run: python -m pytest jobs/tests -q -n 4 --dist loadfile --durations=10',
                      step('Run complete jobs suite for catalog-mention changes'))
        self.assertIn("mentions_only != 'true'",
                      step('Pin and verify published snapshot; build offline CI candidate'))
        self.assertNotIn('        if:', step('Reject tracked private working records'))
        for name in ('Classify UI-only changes using the base branch policy',
                     'Classify dedicated homepage release changes'):
            self.assertIn("        if: github.event_name == 'pull_request'", step(name))
