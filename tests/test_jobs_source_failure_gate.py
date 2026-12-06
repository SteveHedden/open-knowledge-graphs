"""Partial jobs-source failures warn; only a total failure blocks the refresh batch."""
import importlib.util
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[1]
path = root / '.github/workflows/scripts/jobs_source_failure_gate.py'
spec = importlib.util.spec_from_file_location('jobs_source_failure_gate', path)
gate = importlib.util.module_from_spec(spec); sys.modules[spec.name] = gate; spec.loader.exec_module(gate)


class JobsSourceFailureGateTests(unittest.TestCase):
    def test_no_failures_passes(self):
        self.assertEqual(gate.decide(failures='0', sources='44'), gate.Decision(False, 'ok', 'All jobs sources refreshed.'))

    def test_partial_failures_warn_without_failing(self):
        decision = gate.decide(failures='12', sources='44')
        self.assertFalse(decision.fail)
        self.assertEqual(decision.level, 'warning')
        self.assertIn('12 of 44', decision.message)

    def test_total_failure_fails(self):
        for failures, sources in (('44', '44'), ('3', '0')):
            self.assertTrue(gate.decide(failures=failures, sources=sources).fail)

    def test_missing_counts_fail(self):
        for failures, sources in (('', '44'), ('12', ''), (None, None)):
            self.assertTrue(gate.decide(failures=failures, sources=sources).fail)

    def test_workflow_uses_the_gate_instead_of_failing_on_any_source(self):
        workflow = (root / '.github/workflows/update-jobs.yml').read_text(encoding='utf-8')
        self.assertIn('jobs_source_failure_gate.py', workflow)
        self.assertNotIn('Fail the run if any source hard-failed', workflow)


if __name__ == '__main__':
    unittest.main()
