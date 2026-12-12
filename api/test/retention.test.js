import assert from "node:assert/strict";
import test from "node:test";
import {
  generationFromVectorId,
  obsoleteGenerationGroups,
  retireObsoleteGenerations,
} from "../src/retention.js";

const vectorIds = [
  "G3:ontologies:Q1",
  "G3:software:Q2",
  "G2:ontologies:Q3",
  "G1:software:Q4",
  "G1:ontologies:Q5",
  "legacy-Q6",
];

test("retention plan preserves current and previous and ignores unqualified legacy IDs", () => {
  assert.equal(generationFromVectorId("G1:software:Q4"), "G1");
  assert.equal(generationFromVectorId("legacy-Q6"), null);
  assert.deepEqual(obsoleteGenerationGroups(vectorIds, ["G3", "G2"]), [
    { generationId: "G1", ids: ["G1:ontologies:Q5", "G1:software:Q4"] },
  ]);
});

test("retirement is audited before deletion and marked retired only after visibility clears", async () => {
  const events = [];
  const retired = await retireObsoleteGenerations({
    vectorIds,
    retainedGenerations: ["G3", "G2"],
    batchSize: 1,
    markStatus: async ({ generationId, status, mutationIds }) =>
      events.push(["status", generationId, status, [...mutationIds]]),
    deleteBatch: async (ids) => {
      events.push(["delete", ...ids]);
      return `mutation-${ids[0]}`;
    },
    waitUntilAbsent: async (ids) => events.push(["absent", ...ids]),
  });

  assert.equal(retired.length, 1);
  assert.deepEqual(events.map((event) => event[0]), [
    "status",
    "delete",
    "delete",
    "status",
    "absent",
    "status",
  ]);
  assert.equal(events.at(-1)[2], "retired");
});

test("retirement caps default delete requests at Cloudflare's 100-ID limit", async () => {
  const obsolete = Array.from(
    { length: 205 },
    (_, index) => `G1:software:Q${index + 1}`
  );
  const batches = [];
  await retireObsoleteGenerations({
    vectorIds: obsolete,
    retainedGenerations: ["G2"],
    markStatus: async () => {},
    deleteBatch: async (ids) => {
      batches.push([...ids]);
      return `mutation-${batches.length}`;
    },
    waitUntilAbsent: async () => {},
  });

  assert.deepEqual(batches.map((ids) => ids.length), [100, 100, 5]);
});

test("retirement rejects delete batch sizes above the Cloudflare limit", async () => {
  await assert.rejects(
    retireObsoleteGenerations({
      vectorIds,
      retainedGenerations: ["G3", "G2"],
      batchSize: 101,
      markStatus: async () => assert.fail("invalid configuration must fail before mutation"),
      deleteBatch: async () => assert.fail("invalid configuration must not delete"),
      waitUntilAbsent: async () => assert.fail("invalid configuration must not poll"),
    }),
    /between 1 and 100/
  );
});

test("failed deletion remains retiring and is never marked retired", async () => {
  const statuses = [];
  await assert.rejects(
    retireObsoleteGenerations({
      vectorIds,
      retainedGenerations: ["G3", "G2"],
      markStatus: async (state) => statuses.push(state),
      deleteBatch: async () => {
        throw new Error("delete failed");
      },
      waitUntilAbsent: async () => assert.fail("absence check should not run"),
    }),
    /delete failed/
  );
  assert.deepEqual(statuses.map(({ status }) => status), ["retiring", "retiring"]);
  assert.equal(statuses.at(-1).failureReason, "delete failed");
});

test("a later delete failure preserves earlier mutation IDs in the retiring audit", async () => {
  const statuses = [];
  let deletes = 0;
  await assert.rejects(
    retireObsoleteGenerations({
      vectorIds: Array.from(
        { length: 101 },
        (_, index) => `G1:ontologies:Q${index + 1}`
      ),
      retainedGenerations: ["G2"],
      markStatus: async (state) =>
        statuses.push({ ...state, mutationIds: [...state.mutationIds] }),
      deleteBatch: async () => {
        deletes += 1;
        if (deletes === 2) throw new Error("second delete failed");
        return "mutation-1";
      },
      waitUntilAbsent: async () => assert.fail("failed deletion must not poll"),
    }),
    /second delete failed/
  );

  assert.deepEqual(statuses.map(({ status }) => status), ["retiring", "retiring"]);
  assert.deepEqual(statuses.at(-1).mutationIds, ["mutation-1"]);
});

test("delayed deletion is reported pending and a later generation still gets cleaned", async () => {
  const { CleanupPendingError } = await import('../src/retention.js');
  const states = [], pending = [];
  const result = await retireObsoleteGenerations({
    vectorIds: ['G1:software:Q1', 'G2:software:Q2'], retainedGenerations: ['G3'],
    pendingGenerations: [{generation_id: 'G1', retirement_mutation_ids: '["old"]', failure_reason: 'timeout'}],
    markStatus: async state => states.push({...state, mutationIds: [...state.mutationIds]}),
    deleteBatch: async () => 'new',
    waitUntilAbsent: async ids => { if (ids[0].startsWith('G1:')) throw new CleanupPendingError('1 remains'); },
    onPending: async state => pending.push(state),
  });
  assert.deepEqual(result.map(x => x.generationId), ['G2']);
  assert.equal(pending[0].repeated, true);
  assert.equal(pending[0].generationId, 'G1');
  assert.deepEqual(states.filter(x => x.generationId === 'G1').at(-1).mutationIds, ['old', 'new']);
  assert.equal(states.filter(x => x.generationId === 'G1').at(-1).status, 'retiring');
});

test("next run reconciles disappeared pending generations without deleting protected ones", async () => {
  const states = [], deleted = [];
  await retireObsoleteGenerations({
    vectorIds: ['G3:software:Q3', 'G2:software:Q2'], retainedGenerations: ['G3', 'G2'],
    pendingGenerations: ['G1','G2','G3'].map(generation_id => ({generation_id, retirement_mutation_ids: '["original"]'})),
    markStatus: async state => states.push(state),
    deleteBatch: async ids => deleted.push(ids), waitUntilAbsent: async ids => assert.deepEqual(ids, []),
  });
  assert.deepEqual(deleted, []);
  assert.deepEqual([...new Set(states.map(x => x.generationId))], ['G1']);
  assert.equal(states.at(-1).status, 'retired');
  assert.deepEqual(states.at(-1).mutationIds, ['original']);
});

test("next run retries only remaining obsolete IDs", async () => {
  const deleted = [];
  await retireObsoleteGenerations({
    vectorIds: ['G1:software:Q2', 'G2:software:Q3'], retainedGenerations: ['G2'],
    pendingGenerations: [{generation_id: 'G1', retirement_mutation_ids: '[]', failure_reason: 'pending'}],
    markStatus: async () => {}, deleteBatch: async ids => { deleted.push(ids); return 'retry'; },
    waitUntilAbsent: async () => {},
  });
  assert.deepEqual(deleted, [['G1:software:Q2']]);
});
