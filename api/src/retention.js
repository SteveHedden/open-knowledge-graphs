function compareStrings(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

export class CleanupPendingError extends Error {}

export const MAX_DELETE_BATCH_SIZE = 100;

export function generationFromVectorId(id) {
  const match = String(id).match(/^(.+):(ontologies|software):(Q\d+)$/);
  return match ? match[1] : null;
}

export function obsoleteGenerationGroups(vectorIds, retainedGenerations) {
  const retained = new Set(retainedGenerations);
  const groups = new Map();
  for (const id of vectorIds) {
    const generationId = generationFromVectorId(id);
    if (!generationId || retained.has(generationId)) continue;
    if (!groups.has(generationId)) groups.set(generationId, []);
    groups.get(generationId).push(id);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => compareStrings(a, b))
    .map(([generationId, ids]) => ({ generationId, ids: ids.sort(compareStrings) }));
}

export async function retireObsoleteGenerations({
  vectorIds,
  retainedGenerations,
  pendingGenerations = [],
  onPending = null,
  batchSize = MAX_DELETE_BATCH_SIZE,
  markStatus,
  deleteBatch,
  waitUntilAbsent,
  logFn = console.log,
}) {
  if (!Number.isInteger(batchSize) || batchSize < 1 || batchSize > MAX_DELETE_BATCH_SIZE) {
    throw new Error(
      `Vector deletion batch size must be an integer between 1 and ${MAX_DELETE_BATCH_SIZE}`
    );
  }
  const groups = obsoleteGenerationGroups(vectorIds, retainedGenerations);
  const prior = new Map(pendingGenerations.map(row => [row.generation_id, row]));
  // A completed full inventory can reconcile deletes which finished after a
  // previous run timed out. Never retire either protected generation.
  for (const row of pendingGenerations) {
    if (!retainedGenerations.includes(row.generation_id) &&
        !groups.some(group => group.generationId === row.generation_id)) {
      groups.push({ generationId: row.generation_id, ids: [] });
    }
  }
  const retired = [];

  for (const group of groups) {
    const previous = prior.get(group.generationId);
    const mutationIds = JSON.parse(previous?.retirement_mutation_ids || "[]");
    await markStatus({
      generationId: group.generationId,
      status: "retiring",
      mutationIds,
      failureReason: null,
    });
    try {
      for (let offset = 0; offset < group.ids.length; offset += batchSize) {
        const mutationId = await deleteBatch(group.ids.slice(offset, offset + batchSize));
        if (mutationId) mutationIds.push(mutationId);
      }
      await markStatus({
        generationId: group.generationId,
        status: "retiring",
        mutationIds,
        failureReason: null,
      });
      await waitUntilAbsent(group.ids);
      await markStatus({
        generationId: group.generationId,
        status: "retired",
        mutationIds,
        failureReason: null,
      });
      retired.push({ ...group, mutationIds });
    } catch (error) {
      logFn(JSON.stringify({phase: "vector-cleanup-failure", generationId: group.generationId, error: error.message}));
      await markStatus({
        generationId: group.generationId,
        status: "retiring",
        mutationIds,
        failureReason: error instanceof Error ? error.message : String(error),
      });
      if (error instanceof CleanupPendingError && onPending) {
        await onPending({ generationId: group.generationId,
          repeated: Boolean(previous?.failure_reason), message: error.message });
        continue;
      }
      throw error;
    }
  }

  return retired;
}
