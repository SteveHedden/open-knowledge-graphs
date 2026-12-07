// One place for the embedding model, its vector size and the Vectorize index.
// The Worker (query embeddings) and the seeding scripts (catalog embeddings)
// must agree on all three, and an index's dimensions are fixed at creation.
//
// bge-small (384 dimensions) keeps three catalog generations (live, previous
// and the candidate being published) under the Vectorize Free plan's 5M
// stored dimensions: 3 x ~3,870 items x 384 = ~4.5M (Dec 2026). At 768 that
// would be ~8.9M. This is headroom, not a guarantee: past ~4,340 items three
// generations no longer fit, and the options are pruning before seeding the
// candidate, not keeping vectors for catalog-previous, or a paid plan.
export const EMBED_MODEL = "@cf/baai/bge-small-en-v1.5";
export const EMBED_DIMENSIONS = 384;
export const DEFAULT_VECTORIZE_INDEX = "okg-catalog-384";
