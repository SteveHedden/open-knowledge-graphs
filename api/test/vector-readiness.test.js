import assert from 'node:assert/strict';
import test from 'node:test';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import { embeddingProfile } from '../src/embedding-config.js';
import { readinessQueries, PROFILE_READINESS_SCHEMA } from '../src/vector-readiness.js';
import { ensureGenerationState, seedVerifiedGeneration } from '../src/vector-generation.js';
import { getVectorState } from '../src/index.js';

const legacy = embeddingProfile();
const small = embeddingProfile({model: '@cf/baai/bge-small-en-v1.5', dimensions: 384, index: 'okg-catalog-384'});
function fixture(t) {
  const db = new DatabaseSync(':memory:');
  t.after(() => db.close());
  const run = ({sql, params}) => db.prepare(sql).run(...params);
  const first = ({sql, params}) => db.prepare(sql).get(...params) || null;
  function prepare(profile) {
    const q = readinessQueries(profile);
    db.exec(q.schema);
    if (q.registration) run(q.registration);
    return q;
  }
  const workerDb = {prepare(sql) { return {bind(...params) {
    return {first: async () => first({sql, params})};
  }, first: async () => first({sql, params: []})}; }};
  return {db, run, first, prepare, workerDb};
}
function ready(run, q, generationId) {
  run(q.write({generationId, status: 'ready', counts: {total: 1, ontologies: 1, software: 0},
    mutationIds: ['mutation'], failureReason: null}, '2026-12-07T00:00:00Z'));
}

test('additive migration matches runtime schema and preserves legacy readiness', t => {
  const {db, run, first, prepare} = fixture(t);
  const old = prepare(legacy);
  assert.equal(old.schema.trim(), readFileSync(new URL('../migrations/0001_vector_generations.sql', import.meta.url), 'utf8').replace(/\n\n/g, '\n').trim());
  ready(run, old, 'G1');
  const migration = readFileSync(new URL('../migrations/0002_vector_profiles.sql', import.meta.url), 'utf8');
  assert.equal(migration.trim(), PROFILE_READINESS_SCHEMA.trim());
  db.exec(migration);
  db.exec(migration);
  assert.equal(first(old.current('G1')).status, 'ready');
  assert.equal(first(readinessQueries(small).current('G1')), null);
});

test('old ready generation cannot make an empty new index ready or select old reuse', async t => {
  const {run, first, prepare, workerDb} = fixture(t);
  const old = prepare(legacy), next = prepare(small);
  ready(run, old, 'G1');
  assert.equal(first(next.current('G1')), null);
  assert.equal(first(next.latest('G2')), null);
  assert.equal((await getVectorState({DB: workerDb}, 'G1', small)).ready, false);
  assert.equal((await getVectorState({DB: workerDb}, 'G1', legacy)).ready, true);
  const events = [];
  await ensureGenerationState({
    readiness: first(next.current('G1')),
    verifyReady: () => assert.fail('old readiness must not select verification'),
    provision: async () => events.push('provision'),
    seed: async () => {events.push('seed'); ready(run, next, 'G1'); return {};},
  });
  assert.deepEqual(events, ['provision', 'seed']);
  assert.equal((await getVectorState({DB: workerDb}, 'G1', small)).ready, true);
  assert.equal(first(old.current('G1')).status, 'ready');
});

test('baseline, previous and candidate bootstrap independently; rollback selects correct profile', async t => {
  const {run, first, prepare, workerDb} = fixture(t);
  const old = prepare(legacy), next = prepare(small);
  for (const id of ['previous', 'baseline', 'candidate']) ready(run, old, id);
  for (const id of ['previous', 'baseline', 'candidate']) {
    const vectors = [];
    await ensureGenerationState({
      readiness: first(next.current(id)),
      verifyReady: () => assert.fail('each new-profile generation needs bootstrap'),
      provision: async () => {},
      seed: () => seedVerifiedGeneration({generationId: id,
        datasets: {ontologies: [{title: 'Ontology', wikidataId: 'https://www.wikidata.org/wiki/Q1'}]},
        batchSize: 1, embedBatch: async () => [Array(384).fill(0.1)],
        upsertBatch: async batch => {vectors.push(...batch); return 'mutation';},
        waitForVectors: async ids => assert.deepEqual(vectors.map(v => v.id), ids),
        verifyRepresentatives: async () => {},
        writeReadiness: async state => run(next.write(state, '2026-12-07T00:00:00Z')),
        logFn: () => {},
      }),
    });
  }
  for (const profile of [legacy, small]) {
    for (const id of ['previous', 'baseline', 'candidate']) {
      assert.equal((await getVectorState({DB: workerDb}, id, profile)).ready, true);
    }
  }
  run(next.retire({generationId: 'candidate', status: 'retired', mutationIds: ['delete']}));
  assert.equal((await getVectorState({DB: workerDb}, 'candidate', small)).ready, false);
  assert.equal((await getVectorState({DB: workerDb}, 'baseline', small)).ready, true);
  assert.equal((await getVectorState({DB: workerDb}, 'candidate', legacy)).ready, true);
});

test('a ready new-profile generation stays immutable when verification fails', async t => {
  const {run, first, prepare} = fixture(t);
  const q = prepare(small); ready(run, q, 'G1');
  const before = first(q.current('G1'));
  await assert.rejects(ensureGenerationState({readiness: before,
    verifyReady: async () => {throw new Error('missing vectors');},
    provision: () => assert.fail('must not provision'), seed: () => assert.fail('must not reseed'),
  }), /missing vectors/);
  assert.deepEqual(first(q.current('G1')), before);
});

test('profiles cannot share a physical index under different model or dimensions', t => {
  const {prepare} = fixture(t);
  assert.throws(() => embeddingProfile({...small, index: 'okg-catalog'}), /separate index/);
  prepare(small);
  assert.throws(() => prepare(embeddingProfile({...small, model: 'another-model'})), /UNIQUE/);
  assert.throws(() => prepare(embeddingProfile({...small, dimensions: 768})), /UNIQUE/);
  assert.doesNotThrow(() => prepare(small));
});

test('retirement and latest-ready selection are isolated across new profiles', t => {
  const {run, first, prepare} = fixture(t);
  const a = prepare(small), b = prepare(embeddingProfile({...small, index: 'other-index'}));
  ready(run, a, 'G1'); ready(run, b, 'G1'); ready(run, b, 'G2');
  assert.equal(first(a.latest('G1')), null);
  assert.equal(first(b.latest('G1')).generation_id, 'G2');
  run(a.retire({generationId: 'G1', status: 'retired', mutationIds: ['delete']}));
  assert.equal(first(a.current('G1')).status, 'retired');
  assert.equal(first(b.current('G1')).status, 'ready');
});


test('a missing new-profile schema fails closed without adopting legacy readiness', async t => {
  const {run, prepare, workerDb} = fixture(t);
  ready(run, prepare(legacy), 'G1');
  const state = await getVectorState({DB: workerDb}, 'G1', small);
  assert.equal(state.ready, false);
  assert.equal(state.fallbackReason, 'index-not-ready');
  assert.equal(state.vectorGenerationId, null);
});

test('cleanup preserves the original seeding error through retirement', t => {
  const {run, first, prepare}=fixture(t);
  for (const profile of [legacy,small]) {
    const q=prepare(profile);
    run(q.write({generationId:'failed',status:'failed',counts:{total:1,ontologies:1,software:0},mutationIds:['write'],failureReason:'Missing vector'},'2026-12-10T00:00:00Z'));
    run(q.retire({generationId:'failed',status:'retiring',mutationIds:['delete'],failureReason:'Cleanup timed out'}));
    run(q.retire({generationId:'failed',status:'retired',mutationIds:['delete'],failureReason:null}));
    const table=profile.legacy?'vector_generations':'vector_profile_generations';
    assert.equal(first({sql:`SELECT failure_reason FROM ${table} WHERE generation_id = ?`,params:['failed']}).failure_reason,'Missing vector');
  }
});


test('retiring inventory is isolated by embedding profile', t => {
  const {db, run, prepare} = fixture(t);
  const old = prepare(legacy), next = prepare(small);
  run(old.retire({generationId: 'old', status: 'retiring', mutationIds: ['delete'], failureReason: 'pending'}));
  run(next.retire({generationId: 'new', status: 'retiring', mutationIds: [], failureReason: null}));
  const rows = q => db.prepare(q.sql).all(...q.params);
  assert.deepEqual(rows(old.retiring()).map(x => x.generation_id), ['old']);
  assert.deepEqual(rows(next.retiring()).map(x => x.generation_id), ['new']);
});
