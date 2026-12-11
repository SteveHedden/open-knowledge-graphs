"""Offline regression tests for verified, ordered incident recovery."""
import copy
import importlib.util
import unittest
from pathlib import Path
from urllib.parse import urlparse, parse_qs
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / '.github/workflows/scripts/workflow_failure_tracker.py'
WORKFLOW = ROOT / '.github/workflows/track-failures.yml'
spec = importlib.util.spec_from_file_location('workflow_failure_tracker', SCRIPT)
tracker = importlib.util.module_from_spec(spec); spec.loader.exec_module(tracker)


def run(number=10, conclusion='failure', workflow='Publish Catalog Generation', attempt=1):
    return dict(id=number, run_number=number, run_attempt=attempt, conclusion=conclusion,
                workflow_id=1, name=workflow, head_branch='main',
                html_url=f'https://github.com/o/r/actions/runs/{number}')


def job(name, conclusion='success', proof=None, proof_result='success'):
    return dict(name=name, conclusion=conclusion,
                steps=[dict(name=proof, conclusion=proof_result)] if proof else [])


class FakeApi:
    def __init__(self):
        self.issues = []; self.runs = []; self.jobs = {}; self.calls = []
    def __call__(self, method, path, payload=None):
        self.calls.append((method, path, copy.deepcopy(payload)))
        parsed=urlparse(path); page=int(parse_qs(parsed.query).get('page',['1'])[0])
        start=(page-1)*100
        if method=='GET' and parsed.path=='/issues': return copy.deepcopy(self.issues[start:start+100])
        if method=='GET' and '/workflows/' in path:
            return {'workflow_runs': copy.deepcopy(self.runs[start:start+100])}
        if method=='GET' and '/jobs' in path:
            bits=parsed.path.split('/'); key=(int(bits[3]),int(bits[5]))
            return {'jobs': copy.deepcopy(self.jobs.get(key,[])[start:start+100])}
        if method=='GET' and '/labels/' in path:return {'name':'ops'}
        if method=='POST' and path=='/issues':
            item=dict(payload,number=len(self.issues)+1,state='open');self.issues.insert(0,item);return item
        if method=='PATCH':
            number=int(parsed.path.split('/')[2]); item=next(i for i in self.issues if i['number']==number);item.update(payload);return item
        raise AssertionError((method,path,payload))
    def writes(self): return [c for c in self.calls if c[0]!='GET']


class TrackerTests(unittest.TestCase):
    def setUp(self):self.api=FakeApi()
    def track(self,n=10,result='failure',scope='publication',workflow='Publish Catalog Generation',attempt=1):
        return tracker.track(self.api,workflow,scope,result,run(n,result,workflow,attempt))
    def test_first_failure_opens_labelled_owned_issue(self):
        self.assertEqual(self.track(),'open'); issue=self.api.issues[0]
        self.assertEqual(issue['labels'],['ops']);self.assertIn(tracker.MARKER,issue['body'])
    def test_repeat_event_is_idempotent(self):
        self.track(); before=len(self.api.writes());self.assertEqual(self.track(),'none')
        self.assertEqual(len(self.api.writes()),before)
        self.assertEqual(tracker.read_state(self.api.issues[0])['count'],1)
    def test_new_failure_updates_without_comment_spam(self):
        self.track();self.track(11)
        self.assertEqual(tracker.read_state(self.api.issues[0])['count'],2)
        self.assertFalse(any('/comments' in c[1] for c in self.api.calls))
    def test_older_success_cannot_clear_newer_failure(self):
        self.track(11);self.assertEqual(self.track(10,'success'),'none')
        self.assertEqual(self.api.issues[0]['state'],'open')
    def test_recovery_is_one_atomic_idempotent_write(self):
        self.track();before=len(self.api.writes());self.assertEqual(self.track(11,'success'),'close')
        self.assertEqual(len(self.api.writes()),before+1)
        self.assertEqual(self.api.issues[0]['state'],'closed')
        self.assertIn('Recovery verified',self.api.issues[0]['body'])
        self.assertEqual(self.track(11,'success'),'none')
    def test_delayed_failure_cannot_reopen_recovered_issue(self):
        self.track();self.track(12,'success');self.assertEqual(self.track(11),'none')
        self.assertEqual(self.api.issues[0]['state'],'closed')
    def test_new_failure_reopens_and_resets_count(self):
        self.track();self.track(11,'success');self.track(12)
        self.assertEqual(len(self.api.issues),1);self.assertEqual(self.api.issues[0]['state'],'open')
        self.assertEqual(tracker.read_state(self.api.issues[0])['count'],1)
    def test_rerun_attempt_can_recover_same_run(self):
        self.track();self.assertEqual(self.track(10,'success',attempt=2),'close')
        self.assertEqual(self.track(10,attempt=1),'none')
    def test_human_issue_with_same_title_is_not_overwritten(self):
        self.api.issues=[dict(number=10,title='Workflow failing: Publish Catalog Generation',body='Human notes',state='open')]
        self.assertEqual(self.track(),'open');self.assertEqual(self.api.issues[-1]['body'],'Human notes')
    def test_search_incident_is_independent_from_basic_health(self):
        self.track(scope=tracker.SEARCH,workflow=tracker.HEALTH)
        self.assertEqual(self.track(11,'success',tracker.BASIC,tracker.HEALTH),'none')
        self.assertEqual(self.api.issues[0]['state'],'open')
        self.assertEqual(self.track(12,'success',tracker.SEARCH,tracker.HEALTH),'close')
    def test_closed_issue_lookup_paginates(self):
        self.track();owned=self.api.issues[0]
        self.api.issues=[dict(number=i+100,body='unrelated') for i in range(100)]+[owned]
        self.assertEqual(self.track(11,'success'),'close')


class EvidenceTests(unittest.TestCase):
    def outcome(self,jobs,scope=tracker.BASIC,conclusion='success',workflow=tracker.HEALTH):
        return tracker.outcome(workflow,scope,run(conclusion=conclusion,workflow=workflow),jobs)
    def test_skipped_live_check_is_not_recovery(self):
        self.assertIsNone(self.outcome([job('Basic live health',proof='Confirm basic health passed',proof_result='skipped')]))
    def test_basic_proof_is_required(self):
        self.assertEqual(self.outcome([job('Basic live health',proof='Confirm basic health passed')]),'success')
    def test_hourly_run_cannot_recover_daily_search_failure(self):
        self.assertIsNone(self.outcome([job('Basic live health',proof='Confirm basic health passed'),job('Full search health','skipped')],tracker.SEARCH))
    def test_full_job_that_skipped_search_is_not_recovery(self):
        self.assertIsNone(self.outcome([job('Full search health',proof='Verify API search and every MCP tool',proof_result='skipped')],tracker.SEARCH))
    def test_full_search_success_and_failure(self):
        self.assertEqual(self.outcome([job('Full search health',proof='Verify API search and every MCP tool')],tracker.SEARCH),'success')
        self.assertEqual(self.outcome([job('Full search health','failure')],tracker.SEARCH,conclusion='failure'),'failure')
    def test_failed_search_does_not_make_basic_health_failed(self):
        self.assertEqual(self.outcome([job('Basic live health',proof='Confirm basic health passed'),job('Full search health','failure')],conclusion='failure'),'success')
    def test_no_change_publication_does_not_recover(self):
        self.assertIsNone(self.outcome([job('publish',proof=tracker.PROOFS['Publish Catalog Generation'][0],proof_result='skipped')],scope='publication',workflow='Publish Catalog Generation'))
    def test_publication_requires_actual_live_verification(self):
        self.assertEqual(self.outcome([job('publish',proof=tracker.PROOFS['Publish Catalog Generation'][0])],scope='publication',workflow='Publish Catalog Generation'),'success')
    def test_empty_jobs_and_skipped_refresh_jobs_are_not_recovery(self):
        for jobs in ([],[job('resources'),job('software','skipped')]):
            self.assertIsNone(self.outcome(jobs,scope='publication',workflow='Refresh Resources Software and Jobs'))


class ReconciliationTests(unittest.TestCase):
    def test_delayed_first_failure_after_newer_verified_success_does_not_open(self):
        api=FakeApi();old=run(10);new=run(11,'success');api.runs=[new,old]
        api.jobs[(11,1)]=[job('publish',proof=tracker.PROOFS[new['name']][0])]
        tracker.reconcile(api,old);self.assertEqual(api.writes(),[])
    def test_newer_noop_does_not_hide_older_failure(self):
        api=FakeApi();old=run(10);new=run(11,'success');api.runs=[new,old]
        api.jobs[(11,1)]=[job('publish')];api.jobs[(10,1)]=[job('publish','failure')]
        tracker.reconcile(api,old);self.assertEqual(len(api.issues),1)
    def test_newer_hourly_check_does_not_hide_daily_search_failure(self):
        api=FakeApi();old=run(10,'failure',tracker.HEALTH);new=run(11,'success',tracker.HEALTH);api.runs=[new,old]
        api.jobs[(11,1)]=[job('Basic live health',proof='Confirm basic health passed'),job('Full search health','skipped')]
        api.jobs[(10,1)]=[job('Basic live health',proof='Confirm basic health passed'),job('Full search health','failure')]
        tracker.reconcile(api,old);self.assertEqual(len(api.issues),1)
        self.assertEqual(tracker.read_state(api.issues[0])['scope'],tracker.SEARCH)
    def test_repeated_failed_event_does_not_increment_count(self):
        api=FakeApi();event=run();api.runs=[event];api.jobs[(10,1)]=[job('publish','failure')]
        tracker.reconcile(api,event);tracker.reconcile(api,event)
        self.assertEqual(tracker.read_state(api.issues[0])['count'],1)
    def test_specific_attempt_jobs_are_used(self):
        api=FakeApi();event=run(attempt=2,conclusion='success');api.runs=[event]
        api.jobs[(10,2)]=[job('publish',proof=tracker.PROOFS[event['name']][0])]
        tracker.reconcile(api,event)
        self.assertTrue(any('/attempts/2/jobs' in c[1] for c in api.calls))
    def test_other_branch_is_ignored(self):
        api=FakeApi();event=run();event['head_branch']='feature'
        self.assertEqual(tracker.reconcile(api,event),[]);self.assertEqual(api.calls,[])


class WorkflowTests(unittest.TestCase):
    def test_permissions_and_serialization(self):
        text=WORKFLOW.read_text()
        for permission in ('actions: read','contents: read','issues: write'):
            self.assertIn(permission,text)
        self.assertNotIn('contents: write',text);self.assertIn('queue: max',text)
        self.assertIn('branches: [main]',text)
    def test_watched_names_and_required_proof_steps_exist(self):
        text=WORKFLOW.read_text(); workflows={}
        for path in (ROOT/'.github/workflows').glob('*.yml'):
            content=path.read_text(); name=next(line.split(':',1)[1].strip() for line in content.splitlines() if line.startswith('name:'))
            workflows[name]=content
        for name in (*tracker.PROOFS,tracker.HEALTH,'Refresh Resources Software and Jobs'):
            self.assertIn(f'- "{name}"',text);self.assertIn(name,workflows)
        for name,proofs in tracker.PROOFS.items():
            for proof in proofs:self.assertIn(f'name: {proof}',workflows[name])


if __name__=='__main__':unittest.main()
