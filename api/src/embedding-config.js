// One place for the embedding model, its vector size and the Vectorize index.
// The Worker (query embeddings) and the seeding scripts (catalog embeddings)
// must agree on all three, and an index's dimensions are fixed at creation.
export const EMBED_MODEL = "@cf/baai/bge-base-en-v1.5";
export const EMBED_DIMENSIONS = 768;
export const DEFAULT_VECTORIZE_INDEX = "okg-catalog";
