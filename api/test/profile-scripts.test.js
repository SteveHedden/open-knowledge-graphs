import assert from 'node:assert/strict';
import test from 'node:test';
import { DatabaseSync } from 'node:sqlite';
import { embeddingProfile } from '../src/embedding-config.js';
import { readinessQueries } from '../src/vector-readiness.js';

process.env.CLOUDFLARE_ACCOUNT_ID = 'test-account';
process.env.CLOUDFLARE_API_TOKEN = 'test-token';
process.env.VECTORIZE_INDEX_NAME = 'isolated-index';
process.env.RETAIN_GENERATIONS = 'G3,G2';
process.env.VECTOR_VERIFY_INTERVAL_MS = '0';
process.env.VECTOR_VERIFY_TIMEOUT_MS = '20';
const {ACTIVE_PROFILE, readinessFor, latestReadyGenerationOtherThan, ensureReadinessTable} = await import('../scripts/seed.js');
const {main: prune} = await import('../scripts/prune-generations.js');

test('script reads, reuse and pruning use only the selected index/profile', async t => {
  const db = new DatabaseSync(':memory:');
  t.after(() => db.close());
  const old = readinessQueries(embeddingProfile());
  const next = readinessQueries(ACTIVE_PROFILE);
  db.exec(old.schema);
  function write(q, id) {
    const {sql, params} = q.write({generationId: id, status: 'ready',
      counts: {total: 1, ontologies: 1, software: 0}, mutationIds: [], failureReason: null}, '2026-12-07');
    db.prepare(sql).run(...params);
  }
  for (const id of ['G1','G2','G3']) write(old, id);
  const vectors = new Set(['G1:ontologies:Q1','G2:ontologies:Q1','G3:ontologies:Q1']);
  const vectorRequests = [];
  let deferDeletion = false;
  const original = globalThis.fetch;
  t.after(() => {globalThis.fetch = original;});
  globalThis.fetch = async (input, init = {}) => {
    const url = new URL(input), body = init.body ? JSON.parse(init.body) : {};
    let result;
    if (url.pathname.includes('/d1/database/')) {
      const statement = db.prepare(body.sql);
      result = [{results: statement.all(...(body.params || []))}];
    } else {
      vectorRequests.push(url.pathname);
      assert.ok(url.pathname.includes('/indexes/isolated-index/'), 'never touch old physical index');
      if (url.pathname.endsWith('/list')) result = {vectors: [...vectors].map(id => ({id})), isTruncated: false};
      else if (url.pathname.endsWith('/delete_by_ids')) {
        assert.deepEqual(body.ids, ['G1:ontologies:Q1']);
        if (!deferDeletion) body.ids.forEach(id => vectors.delete(id)); result = {mutationId: 'delete-G1'};
      } else if (url.pathname.endsWith('/get_by_ids')) result = body.ids.filter(id => vectors.has(id)).map(id => ({id}));
      else assert.fail(`unexpected remote call ${url.pathname}`);
    }
    return Response.json({success: true, result});
  };
  await ensureReadinessTable();
  assert.equal(await readinessFor('G3'), null);
  assert.equal(await latestReadyGenerationOtherThan('G3'), null);
  await assert.rejects(prune(), /retained generation G3 is not ready/);
  assert.deepEqual(vectorRequests, []);
  for (const id of ['G1','G2','G3']) write(next, id);
  assert.ok(['G1','G2'].includes(await latestReadyGenerationOtherThan('G3')));
  await prune();
  assert.deepEqual([...vectors], ['G2:ontologies:Q1','G3:ontologies:Q1']);
  assert.equal((await readinessFor('G1')).status, 'retired');
  // Exercise the real script timeout, repeat alert, and later reconciliation.
  write(next, 'G1');
  vectors.add('G1:ontologies:Q1');
  deferDeletion = true;
  const warnings = [], warn = console.warn;
  t.after(() => {console.warn = warn;});
  console.warn = text => warnings.push(text);
  await prune();
  assert.equal((await readinessFor('G1')).status, 'retiring');
  assert.match(warnings.at(-1), /Cleanup pending.*G1.*remaining=1 requested=1/);
  await prune();
  assert.match(warnings.at(-1), /Persistent cleanup backlog.*G1/);
  vectors.delete('G1:ontologies:Q1'); // provider completes asynchronously
  const before = vectorRequests.filter(x => x.endsWith('/delete_by_ids')).length;
  await prune();
  assert.equal((await readinessFor('G1')).status, 'retired');
  assert.equal(vectorRequests.filter(x => x.endsWith('/delete_by_ids')).length, before);
  assert.deepEqual([...vectors], ['G2:ontologies:Q1','G3:ontologies:Q1']);
  for (const id of ['G1','G2','G3']) {
    const q = old.current(id);
    assert.equal(db.prepare(q.sql).get(...q.params).status, 'ready');
  }
});
