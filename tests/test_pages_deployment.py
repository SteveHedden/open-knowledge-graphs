"""Exercise Pages deployment identity and bounded retries without a network."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class PagesDeploymentTests(unittest.TestCase):
    def test_deployment_protocol(self):
        subprocess.run(['node', '--test', str(ROOT / 'tests/test_pages_deployment.cjs')], check=True)

    def test_all_publication_paths_use_shared_helper(self):
        for name in ['update-data.yml', 'deploy.yml', 'publish-homepage.yml']:
            text = (ROOT / '.github/workflows' / name).read_text()
            self.assertNotIn('uses: actions/deploy-pages@', text)
            self.assertIn('uses: ./.github/actions/deploy-pages-with-retry', text)

    def test_recovery_reuses_archives_without_build_or_refresh(self):
        text = (ROOT / '.github/workflows/recover-crminf-delivery.yml').read_text()
        for forbidden in ['fetch_data.py', 'generate_pages.py', 'vectors:ensure', 'vectors:seed', 'build-pages', 'npm --prefix api run deploy']:
            self.assertNotIn(forbidden, text)
        self.assertLess(text.index('Verify unchanged baseline delivery'), text.index('Deliver saved candidate'))
        self.assertIn('check_crminf_artifacts.py', text)
        self.assertIn('phase: rollback', text)
