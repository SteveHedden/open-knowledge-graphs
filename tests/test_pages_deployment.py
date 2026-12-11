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
