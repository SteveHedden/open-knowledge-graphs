import assert from "node:assert/strict";
import test from "node:test";
import { ensureGenerationState, seedVerifiedGeneration } from "../src/vector-generation.js";

const datasets = {
  ontologies: [{ title: "Resource", wikidataId: "https://www.wikidata.org/wiki/Q1" }],
  software: [{ title: "Software", wikidataId: "https://www.wikidata.org/wiki/Q1" }],
};

test("candidate is marked ready only after exact vector and representative verification", async () => {
  const states = [];
  const calls = [];
  const result = await seedVerifiedGeneration({
    generationId: "G1",
    datasets,
    batchSize: 1,
    embedBatch: async (texts) => texts.map(() => [0.1, 0.2]),
    upsertBatch: async (vectors) => {
      calls.push(["upsert", vectors[0].id, vectors[0].namespace]);
      return `mutation-${calls.length}`;
    },
    waitForVectors: async (ids) => calls.push(["all-vectors", ...ids]),
    verifyRepresentatives: async (vectors) =>
      calls.push(["representatives", ...vectors.map((vector) => vector.id)]),
    writeReadiness: async (state) => states.push(state),
  });

  assert.deepEqual(result.expectedIds, ["G1:ontologies:Q1", "G1:software:Q1"]);
  assert.deepEqual(states.map(({ status }) => status), ["seeding", "ready"]);
  assert.deepEqual(calls.slice(-3).map(([name]) => name), [
    "upsert",
    "all-vectors",
    "representatives",
  ]);
  assert.equal(result.mutationIds.length, 2);
});

test("partial batch failure records failed state and never verifies or marks ready", async () => {
  const states = [];
  let upserts = 0;
  let verified = false;
  await assert.rejects(
    seedVerifiedGeneration({
      generationId: "G1",
      datasets,
      batchSize: 1,
      embedBatch: async (texts) => texts.map(() => [0.1]),
      upsertBatch: async () => {
        upserts += 1;
        if (upserts === 2) throw new Error("batch failed");
        return "mutation-1";
      },
      waitForVectors: async () => {
        verified = true;
      },
      verifyRepresentatives: async () => {
        verified = true;
      },
      writeReadiness: async (state) => states.push(state),
    }),
    /batch failed/
  );

  assert.equal(verified, false);
  assert.deepEqual(states.map(({ status }) => status), ["seeding", "failed"]);
  assert.equal(states.some(({ status }) => status === "ready"), false);
  assert.deepEqual(states.at(-1).mutationIds, ["mutation-1"]);
});

test("failed exact-vector verification cannot create a readiness record", async () => {
  const states = [];
  await assert.rejects(
    seedVerifiedGeneration({
      generationId: "G1",
      datasets,
      embedBatch: async (texts) => texts.map(() => [0.1]),
      upsertBatch: async () => "mutation",
      waitForVectors: async () => {
        throw new Error("not query-visible");
      },
      verifyRepresentatives: async () => {},
      writeReadiness: async (state) => states.push(state),
    }),
    /not query-visible/
  );
  assert.deepEqual(states.map(({ status }) => status), ["seeding", "failed"]);
});

test("ready verification failure never provisions or reseeds", async () => {
  let provisioned = false;
  let seeded = false;
  await assert.rejects(
    ensureGenerationState({
      readiness: { status: "ready" },
      verifyReady: async () => {
        throw new Error("ready inventory is corrupt");
      },
      provision: async () => {
        provisioned = true;
      },
      seed: async () => {
        seeded = true;
      },
    }),
    /ready inventory is corrupt/
  );
  assert.equal(provisioned, false);
  assert.equal(seeded, false);
});

test("only a non-ready generation provisions before seeding", async () => {
  const calls = [];
  await ensureGenerationState({
    readiness: { status: "failed" },
    verifyReady: async () => assert.fail("failed generation cannot use ready path"),
    provision: async () => calls.push("provision"),
    seed: async () => calls.push("seed"),
  });
  assert.deepEqual(calls, ["provision", "seed"]);
});

const reuseDatasets = {
  ontologies: [
    { title: "Unchanged", wikidataId: "https://www.wikidata.org/wiki/Q1" },
    { title: "Edited", wikidataId: "https://www.wikidata.org/wiki/Q2" },
    { title: "Old vector without hash", wikidataId: "https://www.wikidata.org/wiki/Q3" },
    { title: "Wrong size", wikidataId: "https://www.wikidata.org/wiki/Q4" },
  ],
  software: [{ title: "New item", wikidataId: "https://www.wikidata.org/wiki/Q5" }],
};

function seedWithReuse({ previous, loader, embedBatch }) {
  const embeddedTexts = [];
  const upserted = [];
  const states = [];
  const key = (text) => `key:${text}`;
  const run = seedVerifiedGeneration({
    generationId: "G2",
    datasets: reuseDatasets,
    batchSize: 10,
    embeddingKey: key,
    embeddingDimensions: 2,
    loadReusableVectors:
      loader ||
      (async (batch) => batch.map(({ item }) => previous[item.title] ?? null)),
    embedBatch:
      embedBatch ||
      (async (texts) => {
        embeddedTexts.push(...texts);
        return texts.map(() => [0.9, 0.9]);
      }),
    upsertBatch: async (vectors) => {
      upserted.push(...vectors);
      return "mutation";
    },
    waitForVectors: async () => {},
    verifyRepresentatives: async () => {},
    writeReadiness: async (state) => states.push(state),
  });
  return { run, embeddedTexts, upserted, states, key };
}

test("unchanged items reuse earlier vectors; changed, unhashed, wrong-size and new items are embedded", async () => {
  const unchangedText = "title: Unchanged";
  const previous = {
    Unchanged: { values: [0.1, 0.2], metadata: { textHash: `key:${unchangedText}` } },
    Edited: { values: [0.3, 0.4], metadata: { textHash: "key:title: Edited before" } },
    "Old vector without hash": { values: [0.5, 0.6], metadata: {} },
    "Wrong size": { values: [0.7], metadata: { textHash: "key:title: Wrong size" } },
  };
  const { run, embeddedTexts, upserted } = seedWithReuse({ previous });
  const result = await run;

  assert.equal(result.reusedVectorCount, 1);
  assert.equal(result.reused, false);
  assert.deepEqual(result.mutationIds, ["mutation"]);
  assert.equal(result.embedded, 4);
  assert.deepEqual(embeddedTexts, [
    "title: Edited",
    "title: Old vector without hash",
    "title: Wrong size",
    "title: New item",
  ]);
  const byTitle = Object.fromEntries(upserted.map((vector) => [vector.metadata.title, vector]));
  assert.deepEqual(byTitle.Unchanged.values, [0.1, 0.2]);
  assert.deepEqual(byTitle.Edited.values, [0.9, 0.9]);
  assert.equal(byTitle.Unchanged.id, "G2:ontologies:Q1");
  assert.equal(byTitle.Unchanged.namespace, "G2");
  assert.equal(byTitle.Unchanged.metadata.generationId, "G2");
  for (const vector of upserted) {
    assert.equal(vector.metadata.textHash, `key:title: ${vector.metadata.title}`);
  }
});

test("a fully unchanged catalog makes no embedding call", async () => {
  const previous = Object.fromEntries(
    [...reuseDatasets.ontologies, ...reuseDatasets.software].map(({ title }) => [
      title,
      { values: [0.1, 0.2], metadata: { textHash: `key:title: ${title}` } },
    ])
  );
  let calls = 0;
  const { run } = seedWithReuse({
    previous,
    embedBatch: async (texts) => {
      calls += 1;
      return texts.map(() => [0, 0]);
    },
  });
  const result = await run;
  assert.equal(calls, 0);
  assert.equal(result.reusedVectorCount, 5);
  assert.equal(result.reused, false);
});

test("a failed reuse lookup falls back to embedding the batch", async () => {
  const { run, embeddedTexts } = seedWithReuse({
    loader: async () => {
      throw new Error("get_by_ids unavailable");
    },
  });
  const result = await run;
  assert.equal(result.embedded, 5);
  assert.equal(embeddedTexts.length, 5);
});

test("a fresh embedding of the wrong size fails the generation", async () => {
  const { run, states } = seedWithReuse({
    previous: {},
    embedBatch: async (texts) => texts.map(() => [0.1, 0.2, 0.3]),
  });
  await assert.rejects(run, /dimension mismatch/);
  assert.deepEqual(states.map(({ status }) => status), ["seeding", "failed"]);
});

test("reuse cannot be switched on without a key and a vector size", async () => {
  await assert.rejects(
    seedVerifiedGeneration({
      generationId: "G2",
      datasets: reuseDatasets,
      loadReusableVectors: async () => [],
      embedBatch: async () => [],
      upsertBatch: async () => "m",
      waitForVectors: async () => {},
      verifyRepresentatives: async () => {},
      writeReadiness: async () => {},
    }),
    /needs embeddingKey and embeddingDimensions/
  );
});
