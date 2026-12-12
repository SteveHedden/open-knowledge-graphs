import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { tick, scheduleDay, WORKFLOW } from '../src/scheduler.js';
import worker, { RefreshCoordinator } from '../src/index.js';

const TIME = Date.parse('2026-12-12T06:17:00Z');
const DAY = '2026-12-12';
const env = { ENABLED: 'true', GITHUB_TOKEN: 'test-only' };
function memory() {
  const values = new Map();
  return { values, get: async key => structuredClone(values.get(key)),
    put: async (key, value) => { values.set(key, structuredClone(value)); } };
}
function run(extra = {}) {
  return { id: 42, status: 'completed', path: `.github/workflows/${WORKFLOW}`,
    head_branch: 'main', event: 'workflow_dispatch', display_title: 'Manual run', ...extra };
}
function harness(options = {}) {
  const storage = options.storage || memory();
  const calls = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, ...init });
    if (init.method === 'POST') {
      assert.equal((await storage.get(`day:${DAY}`)).outcome, 'attempting');
      if (options.post) return options.post(url, init);
      return Response.json({ workflow_run_id: 99 });
    }
    if (options.get) return options.get(url, init);
    return Response.json({ workflow_runs: [] });
  };
  return { storage, calls, args: { storage, env, scheduledTime: TIME, now: TIME, fetchImpl },
    posts: () => calls.filter(c => c.method === 'POST') };
}

test('disabled configuration does not read state, credentials or GitHub', async () => {
  assert.deepEqual(await tick({ env: { ENABLED: 'false' } }), { outcome: 'disabled' });
});

test('date uses Costa Rica midnight window and rejects stale/unexpected ticks', () => {
  assert.equal(scheduleDay(TIME, TIME), DAY);
  assert.equal(scheduleDay(TIME + 20 * 60_000, TIME + 20 * 60_000), DAY);
  for (const [scheduled, now] of [[TIME, TIME + 31 * 60_000], [TIME + 120_000, TIME], [NaN, TIME], [TIME - 60_000, TIME]]) {
    assert.throws(() => scheduleDay(scheduled, now));
  }
});

test('missing credential fails before accessing GitHub', async () => {
  const h = harness();
  await assert.rejects(tick({ ...h.args, env: { ENABLED: 'true' } }), /credential/);
  assert.equal(h.calls.length, 0);
});

test('dispatches only configured workflow/main and records returned run ID', async () => {
  const h = harness();
  assert.deepEqual(await tick(h.args), { outcome: 'dispatched', day: DAY, runId: 99 });
  const post = h.posts()[0];
  assert.ok(post.url.endsWith(`/actions/workflows/${WORKFLOW}/dispatches`));
  assert.deepEqual(JSON.parse(post.body), { ref: 'main', inputs: { scheduler_key: DAY } });
  assert.equal(post.redirect, 'error');
  assert.equal(h.calls.filter(c => c.method === 'GET').length, 6);
  assert.ok(decodeURIComponent(h.calls[0].url).includes(`created=>=${DAY}T06:00:00Z`));
});

test('repeated tick and restarted coordinator do not POST again', async () => {
  const h = harness(); await tick(h.args); await tick(h.args);
  const restarted = harness({ storage: h.storage }); await tick(restarted.args);
  assert.equal(h.posts().length, 1); assert.equal(restarted.calls.length, 0);
});

test('204 and accepted response with unreadable body are terminal receipts', async () => {
  for (const post of [() => new Response(null, { status: 204 }), () => new Response('broken', { status: 200 })]) {
    const h = harness({ post }); assert.equal((await tick(h.args)).outcome, 'dispatched');
    await tick(h.args); assert.equal(h.posts().length, 1);
  }
});

test('existing batch counts even if failed; manual retry stays a deliberate action', async () => {
  for (const event of ['schedule', 'workflow_dispatch']) {
    const h = harness({ get: () => Response.json({ workflow_runs: [run({ event, conclusion: 'failure' })] }) });
    assert.equal((await tick(h.args)).outcome, 'covered'); assert.equal(h.posts().length, 0);
  }
});

test('checks every active state, including older standalone refreshes', async () => {
  for (const status of ['queued', 'in_progress', 'waiting', 'pending', 'requested']) {
    const h = harness({ get: url => Response.json({ workflow_runs:
      new URL(url).searchParams.get('status') === status ? [run({ status, path: '.github/workflows/update-software.yml', created_at: '2026-12-11T00:00:00Z' })] : [] }) });
    assert.equal((await tick(h.args)).outcome, 'waiting'); assert.equal(h.posts().length, 0);
    assert.equal(h.storage.values.size, 0); // a later tick may try when the writer is gone
  }
});

test('other branches and unrelated workflows do not suppress refresh', async () => {
  const h = harness({ get: url => Response.json({ workflow_runs: url.includes('/actions/runs?') ? [
    run({ head_branch: 'feature', status: 'in_progress' }),
    run({ path: '.github/workflows/validate.yml', status: 'in_progress' }),
  ] : [run({ head_branch: 'feature' })] }) });
  assert.equal((await tick(h.args)).outcome, 'dispatched');
});

test('a lookup failure or malformed response fails closed before dispatch', async () => {
  for (const get of [() => new Response('', { status: 503 }), () => Response.json({}),
    () => Response.json({ workflow_runs: [{}] }), () => { throw new Error('network'); }]) {
    const h = harness({ get }); await assert.rejects(tick(h.args)); assert.equal(h.posts().length, 0);
  }
});

test('paginates run lists and finds an existing batch beyond page one', async () => {
  const h = harness({ get: url => Response.json({ workflow_runs: new URL(url).searchParams.get('page') === '1'
    ? Array.from({ length: 100 }, (_, i) => run({ id: i, head_branch: 'feature' })) : [run()] }) });
  assert.equal((await tick(h.args)).outcome, 'covered'); assert.equal(h.calls.length, 2);
});

test('exhausting pagination never permits a speculative dispatch', async () => {
  const h = harness({ get: () => Response.json({ workflow_runs: Array.from({ length: 100 }, (_, i) => run({ id: i, head_branch: 'feature' })) }) });
  await assert.rejects(tick(h.args), /pagination/); assert.equal(h.posts().length, 0);
});

test('timeout after POST is reconciled by unique daily run title, never retried', async () => {
  const h = harness({ post: () => { throw new Error('timeout including sensitive remote details'); } });
  assert.equal((await tick(h.args)).outcome, 'uncertain');
  assert.equal((await tick(h.args)).outcome, 'needs-review'); assert.equal(h.posts().length, 1);
  const recovered = harness({ storage: h.storage, get: () => Response.json({ workflow_runs: [run({ display_title: `Nightly catalog refresh ${DAY}` })] }) });
  assert.deepEqual(await tick(recovered.args), { outcome: 'dispatched', day: DAY, runId: 42, reconciled: true });
  assert.equal(recovered.posts().length, 0);
  assert.ok(!JSON.stringify([...h.storage.values]).includes('sensitive'));
});

test('crash marker prevents resending even if no run is yet visible', async () => {
  const h = harness(); await h.storage.put(`day:${DAY}`, { outcome: 'attempting', day: DAY });
  assert.equal((await tick(h.args)).outcome, 'needs-review'); assert.equal(h.posts().length, 0);
});

test('HTTP rejection and server uncertainty retain receipts without retry storms', async () => {
  for (const status of [401, 403, 422, 429, 500, 502]) {
    const h = harness({ post: () => new Response('', { status }) });
    const result = await tick(h.args);
    assert.equal(result.outcome, status < 500 ? 'rejected' : 'uncertain');
    await tick(h.args); assert.equal(h.posts().length, 1);
  }
});

test('failure to persist accepted response leaves pre-POST marker for recovery', async () => {
  const h = harness(); const put = h.storage.put;
  h.storage.put = async (key, value) => { if (value.outcome === 'dispatched') throw new Error('storage failed'); await put(key, value); };
  await assert.rejects(tick(h.args), /storage failed/);
  h.storage.put = put;
  assert.equal((await tick(h.args)).outcome, 'needs-review'); assert.equal(h.posts().length, 1);
});

test('Durable Object serializes concurrent ticks into a single dispatch', async () => {
  const h = harness(); const oldFetch = globalThis.fetch; const oldNow = Date.now;
  globalThis.fetch = h.args.fetchImpl; Date.now = () => TIME;
  try {
    const coordinator = new RefreshCoordinator({ storage: h.storage }, env);
    const req = () => new Request('https://internal/tick', { method: 'POST', body: JSON.stringify({ scheduledTime: TIME }) });
    const results = await Promise.all([coordinator.fetch(req()), coordinator.fetch(req())]);
    assert.deepEqual(await results[0].json(), await results[1].json()); assert.equal(h.posts().length, 1);
  } finally { globalThis.fetch = oldFetch; Date.now = oldNow; }
});

test('worker has no public HTTP trigger and disabled handler touches nothing', async () => {
  assert.equal(worker.fetch, undefined); await worker.scheduled({}, { ENABLED: 'false' });
});

test('ambiguous result and final blocked tick surface as failed scheduled events', async () => {
  for (const outcome of ['uncertain', 'rejected', 'needs-review', 'waiting']) {
    const fake = { ENABLED: 'true', REFRESH_COORDINATOR: { idFromName: () => 'singleton', get: () => ({ fetch: async () => Response.json({ outcome }) }) } };
    await assert.rejects(worker.scheduled({ scheduledTime: TIME + 20 * 60_000 }, fake), /requires attention/);
  }
});

test('shipping configuration is inert and existing GitHub cron remains in place', () => {
  const config = readFileSync(new URL('../wrangler.toml', import.meta.url), 'utf8');
  const workflow = readFileSync(new URL('../../.github/workflows/refresh-catalog-data.yml', import.meta.url), 'utf8');
  assert.match(config, /ENABLED = "false"/); assert.match(config, /crons = \[\]/);
  assert.match(config, /workers_dev = false/); assert.match(config, /new_sqlite_classes = \["RefreshCoordinator"\]/);
  assert.match(workflow, /cron: "17 6 \* \* \*"/);
  assert.match(workflow, /scheduler_key:/); assert.match(workflow, /Nightly catalog refresh/);
});
