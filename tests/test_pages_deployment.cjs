const { test } = require('node:test');
const assert = require('node:assert/strict');
const deploy = require('../.github/actions/deploy-pages-with-retry/deploy.cjs');
function fixture(statuses = ['succeed']) {
  const posts = [], gets = [], outputs = {};
  let clock = 0;
  const args = {
    context: { repo: {owner: 'o', repo: 'r'}, runId: 123, sha: 'unchanged-sha' },
    runAttempt: '1', artifactName: 'candidate',
    now: () => clock, sleep: async ms => {clock += ms;}, timeout: 20000,
    core: {getIDToken: async () => 'test-token', setSecret() {}, info() {}, setOutput(k,v) {outputs[k]=v;}},
    github: {
      rest: {actions: {listWorkflowRunArtifacts: {}}},
      paginate: async () => [{id: 17,name:'candidate',size_in_bytes:200}],
      request: async (route, payload) => {
        if (route.startsWith('POST')) { posts.push(payload);return {data:{id:`deployment-${posts.length}`,page_url:'https://example.test'}}; }
        gets.push(payload);return {data:{status: statuses.shift() || 'in_progress'}};
      }
    }
  };
  return {args,posts,gets,outputs};
}
test('distinct identity across runs, reruns, artifacts and service attempts', () => {
 const values = [[1,1,2,1],[2,1,2,1],[1,2,2,1],[1,1,3,1],[1,1,2,2]].map(x=>deploy.buildVersion(...x));
 assert.equal(new Set(values).size,5);values.forEach(x=>assert.match(x,/^[a-f0-9]{40}$/));
});
test('polls returned deployment ID, not trigger SHA; emits actual ID and URL', async () => {
 const f=fixture();await deploy(f.args);
 assert.equal(f.gets[0].pages_deployment_id,'deployment-1');
 assert.notEqual(f.posts[0].pages_build_version,'unchanged-sha');
 assert.deepEqual(f.outputs,{deployment_id:'deployment-1',page_url:'https://example.test'});
});
test('only terminal service failure creates a new deployment identity', async () => {
 const f=fixture(['deployment_failed','succeed']);await deploy(f.args);
 assert.equal(f.posts.length,2);assert.notEqual(f.posts[0].pages_build_version,f.posts[1].pages_build_version);
 assert.equal(f.posts[0].artifact_id,f.posts[1].artifact_id);
});
test('content failure and timeout do not repeat deployment', async () => {
 for(const statuses of [['deployment_content_failed'],['in_progress']]) {
  const f=fixture(statuses);await assert.rejects(deploy(f.args));assert.equal(f.posts.length,1);
 }
});
test('ambiguous POST failure is not retried', async () => {
 const f=fixture();let calls=0;f.args.github.request=async()=>{calls++;throw new Error('lost response');};
 await assert.rejects(deploy(f.args));assert.equal(calls,1);
});
test('bounds terminal retries and rejects missing or ambiguous artifacts', async () => {
 const f=fixture(['deployment_failed','deployment_failed','deployment_failed']);
 await assert.rejects(deploy(f.args));assert.equal(f.posts.length,3);
 for(const artifacts of [[],[{id:1,name:'candidate',size_in_bytes:1},{id:2,name:'candidate',size_in_bytes:1}]]) {
  const g=fixture();g.args.github.paginate=async()=>artifacts;
  await assert.rejects(deploy(g.args));assert.equal(g.posts.length,0);
 }
});
