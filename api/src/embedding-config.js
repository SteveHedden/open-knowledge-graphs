// Shared by query embeddings and catalog seeding. Keep the existing model and
// index until a separately verified migration is ready; vector reuse alone does
// not resolve the storage limit or authorize resuming semantic search.
export const EMBED_MODEL = "@cf/baai/bge-base-en-v1.5";
export const EMBED_DIMENSIONS = 768;
export const DEFAULT_VECTORIZE_INDEX = "okg-catalog";

// Immutable identity of the pre-profile readiness table. Never derive these
// values from the active configuration: a future model switch must not adopt it.
export const LEGACY_EMBEDDING_PROFILE = Object.freeze({
  model: "@cf/baai/bge-base-en-v1.5",
  dimensions: 768,
  index: "okg-catalog",
});

export function embeddingProfile({
  model = EMBED_MODEL,
  dimensions = EMBED_DIMENSIONS,
  index = DEFAULT_VECTORIZE_INDEX,
} = {}) {
  if (!model || !index || !Number.isInteger(dimensions) || dimensions < 1) {
    throw new Error("Invalid embedding profile");
  }
  const legacy = model === LEGACY_EMBEDDING_PROFILE.model &&
    dimensions === LEGACY_EMBEDDING_PROFILE.dimensions &&
    index === LEGACY_EMBEDDING_PROFILE.index;
  if (index === LEGACY_EMBEDDING_PROFILE.index && !legacy) {
    throw new Error("A different embedding model requires a separate index");
  }
  return Object.freeze({ model, dimensions, index, legacy,
    id: JSON.stringify([model, dimensions, index]) });
}
