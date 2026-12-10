import { buildSemanticProjection, buildVectorRecord, vectorId } from "./semantic.js";

export function catalogSeedItems(datasets) {
  return [
    ...(datasets.ontologies || []).map((item) => ({ dataset: "ontologies", item })),
    ...(datasets.software || []).map((item) => ({ dataset: "software", item })),
  ];
}

export function expectedVectorIds(generationId, datasets) {
  return catalogSeedItems(datasets)
    .map(({ dataset, item }) => vectorId(generationId, dataset, item))
    .sort();
}

/**
 * A ready generation is immutable. Its acceptance path is deliberately
 * read-only: verification failures surface to the caller and never fall
 * through into provisioning or reseeding. Only a missing or non-ready row may
 * enter the mutating preparation path.
 */
export async function ensureGenerationState({
  readiness,
  verifyReady,
  provision,
  seed,
}) {
  if (readiness?.status === "ready") {
    const result = await verifyReady();
    return { ...result, reused: true, mutationIds: [] };
  }

  await provision();
  return seed();
}

/**
 * Build an isolated candidate, verify it, and only then make it ready. All
 * infrastructure operations are injected so this orchestration is fully
 * network-free in tests and usable by the Cloudflare REST seeder.
 */
export async function seedVerifiedGeneration({
  generationId,
  datasets,
  batchSize = 100,
  embedBatch,
  upsertBatch,
  waitForVectors,
  verifyRepresentatives,
  writeReadiness,
  embeddingKey = null,
  embeddingDimensions = null,
  loadReusableVectors = null,
  logFn = () => {},
}) {
  if (loadReusableVectors && (!embeddingKey || !embeddingDimensions)) {
    throw new Error("Vector reuse needs embeddingKey and embeddingDimensions");
  }
  const seedItems = catalogSeedItems(datasets);
  const expectedIds = expectedVectorIds(generationId, datasets);
  const counts = {
    total: seedItems.length,
    ontologies: (datasets.ontologies || []).length,
    software: (datasets.software || []).length,
  };
  const mutations = [];
  const representativeVectors = [];
  let embedded = 0;
  let reusedVectorCount = 0;

  await writeReadiness({
    generationId,
    status: "seeding",
    counts,
    mutationIds: [],
    failureReason: null,
  });

  try {
    for (let offset = 0; offset < seedItems.length; offset += batchSize) {
      const batch = seedItems.slice(offset, offset + batchSize);
      const projections = batch.map(({ item }) => buildSemanticProjection(item));
      const keys = embeddingKey ? projections.map((projection) => embeddingKey(projection)) : null;
      const embeddings = new Array(batch.length).fill(null);

      if (loadReusableVectors) {
        let previous = [];
        try {
          previous = await loadReusableVectors(batch);
        } catch (error) {
          // Reuse only saves work. If the lookup fails, embed this batch in full.
          logFn(`Vector reuse lookup failed; embedding batch: ${error?.message || error}`);
        }
        previous?.forEach?.((candidate, index) => {
          if (isReusable(candidate, keys[index], embeddingDimensions)) {
            embeddings[index] = candidate.values;
          }
        });
      }

      const missing = embeddings.flatMap((values, index) => (values ? [] : [index]));
      if (missing.length) {
        const fresh = await embedBatch(missing.map((index) => projections[index]));
        if (!Array.isArray(fresh) || fresh.length !== missing.length) {
          throw new Error(
            `Embedding count mismatch: expected ${missing.length}, received ${fresh?.length ?? 0}`
          );
        }
        missing.forEach((batchIndex, freshIndex) => {
          const values = fresh[freshIndex];
          if (embeddingDimensions && values?.length !== embeddingDimensions) {
            throw new Error(
              `Embedding dimension mismatch: expected ${embeddingDimensions}, received ${values?.length ?? 0}`
            );
          }
          embeddings[batchIndex] = values;
        });
      }
      embedded += missing.length;
      reusedVectorCount += batch.length - missing.length;

      const vectors = batch.map(({ dataset, item }, index) => {
        const vector = buildVectorRecord(item, dataset, generationId, embeddings[index]);
        if (keys) vector.metadata.textHash = keys[index];
        return vector;
      });
      const mutationId = await upsertBatch(vectors);
      if (mutationId) mutations.push(mutationId);
      logFn(JSON.stringify({phase:"vector-upsert",generationId,batch:mutations.length,submitted:Math.min(offset+batch.length,seedItems.length),total:seedItems.length,mutationId}));

      for (const vector of vectors) {
        if (!representativeVectors.some((candidate) => candidate.metadata.dataset === vector.metadata.dataset)) {
          representativeVectors.push(vector);
        }
      }
    }

    await waitForVectors(expectedIds);
    await verifyRepresentatives(representativeVectors);
    await writeReadiness({
      generationId,
      status: "ready",
      counts,
      mutationIds: mutations,
      failureReason: null,
    });

    logFn(`Generation ${generationId}: embedded=${embedded} reused=${reusedVectorCount}`);
    return { generationId, counts, mutationIds: mutations, expectedIds, embedded, reusedVectorCount, reused: false };
  } catch (error) {
    await writeReadiness({
      generationId,
      status: "failed",
      counts,
      mutationIds: mutations,
      failureReason: error instanceof Error ? error.message : String(error),
    });
    throw error;
  }
}

/**
 * A previous vector is reused only when it was made from the same text by
 * the same model (its textHash matches) and has the expected size. Anything
 * else, including vectors written before textHash existed, is embedded again.
 */
export function isReusable(candidate, expectedKey, dimensions) {
  return Boolean(
    candidate &&
      expectedKey &&
      candidate.metadata?.textHash === expectedKey &&
      Array.isArray(candidate.values) &&
      candidate.values.length === dimensions &&
      candidate.values.every((value) => Number.isFinite(value))
  );
}
