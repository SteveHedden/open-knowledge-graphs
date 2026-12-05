"""Check the narrow Pages service retry boundary without network access."""
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTION = ROOT / '.github/actions/deploy-pages-with-retry'

class PagesDeploymentRetryTests(unittest.TestCase):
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

    def test_reuses_artifact_and_keeps_existing_live_gate(self):
        action=(ACTION/'action.yml').read_text()
        self.assertEqual(action.count('uses: actions/deploy-pages@v4'),3)
        self.assertEqual(action.count('artifact_name: ${{ inputs.artifact_name }}'),3)
        self.assertNotIn('upload-pages-artifact',action)
        self.assertIn("if: steps.first_status.outputs.result == 'true'",action)
        self.assertIn("if: steps.second_status.outputs.result == 'true'",action)
        self.assertIn('exit 1',action)
        workflow=(ROOT/'.github/workflows/update-data.yml').read_text()
        self.assertIn('uses: ./.github/actions/deploy-pages-with-retry',workflow)
        self.assertIn("steps.candidate_deploy.outcome == 'success'",workflow)
        self.assertIn('Verify automatic rollback live',workflow)

if __name__ == '__main__':
    unittest.main()
