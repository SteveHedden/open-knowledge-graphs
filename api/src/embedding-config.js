// Shared by query embeddings and catalog seeding. Keep the existing model and
// index until a separately verified migration is ready; vector reuse alone does
// not resolve the storage limit or authorize resuming semantic search.
export const EMBED_MODEL = "@cf/baai/bge-base-en-v1.5";
export const EMBED_DIMENSIONS = 768;
export const DEFAULT_VECTORIZE_INDEX = "okg-catalog";
