# OKG API generation contract

The API never treats the long-lived `okg-catalog` Vectorize index as one mutable catalog. Each Task 21 catalog generation is an immutable Vectorize namespace. Vector IDs are globally unique:

```text
<generationId>:<dataset>:<QID>
```

`dataset` is `ontologies` or `software`, so a Wikidata item present in both catalogs cannot collide. The generation ID is also stored as the vector namespace and in metadata.

## Prepare a generation

The existing index uses `@cf/baai/bge-base-en-v1.5` (768 dimensions).
Semantic search resumes on this existing model and index after verifying the
current and rollback catalog generations. Vector reuse, profile-scoped readiness
and fail-closed usage budgets are enabled; the smaller model was not adopted
after the targeted retrieval comparison (#587).

Apply the D1 readiness migration once:

```sh
npm run d1:migrate
```

Provision and verify the string metadata indexes used by live filters before
the first generation is seeded:

```sh
CLOUDFLARE_ACCOUNT_ID=... \
CLOUDFLARE_API_TOKEN=... \
npm run vectors:provision
```

`vectors:ensure` performs this provisioning automatically for a missing or
non-ready generation before its first upsert. A generation already marked
`ready` is immutable: ensure uses a verification path that does not rewrite vectors or generation readiness, and
any missing metadata index or vector mismatch aborts instead of reseeding it.

From the exact catalog commit/worktree that will be published, ensure its `data/manifest.json` generation:

```sh
CLOUDFLARE_ACCOUNT_ID=... \
CLOUDFLARE_API_TOKEN=... \
npm run vectors:ensure
```

The token needs Workers Scripts edit/deploy, Workers AI, Vectorize read/write,
and D1 edit permissions because the publication and rollback workflows also
deploy or restore the API Worker. `CLOUDFLARE_D1_DATABASE_ID` and
`VECTORIZE_INDEX_NAME` may override their OKG defaults.

The seeder:

1. verifies the `dataset` and `category` string metadata indexes;
2. writes a `seeding` readiness row;
3. embeds the deterministic labeled projection in `src/semantic.js`, reusing
   unchanged vectors (see below);
4. upserts generation-qualified vectors into an isolated namespace;
5. polls every generation-qualified expected ID until its vector and provenance are visible;
6. after visibility stabilizes, verifies the generation's complete, exact ID inventory;
7. verifies representative ontology and software namespace queries; and
8. only then marks the D1 row `ready`.

A partial batch, visibility timeout, count mismatch, or representative-query failure records `failed`; it never marks the namespace ready.

### Reusing unchanged vectors

Each vector stores `textHash`, a SHA-256 of the model name, vector size and
projection text. When seeding a new generation, the seeder finds the most
recently verified `ready` generation for the same embedding profile in D1, fetches the same items from it by
ID, and copies a vector only when its `textHash` and size match. Everything
else (new or edited items, vectors written before `textHash` existed, missing
vectors) is embedded. The copy is upserted under the new generation's ID,
namespace and metadata, so each generation stays isolated and is verified as
before. If the lookup fails, the batch is embedded in full.

Between consecutive December 2026 catalog generations, 0 to 24 of about 3,870
items changed, so a publish embeds tens of items instead of all of them. The
model, vector size and default index name live in `src/embedding-config.js`,
shared by the Worker and the scripts.

`vectors:ensure` is idempotent: if the exact D1 readiness row, metadata indexes,
ID inventory, counts, every vector's provenance, and representative namespace
queries already verify, it performs zero embeddings and zero Vectorize writes; paid verification queries still reserve usage counters.
If that read-only check fails for a ready row, the command fails closed. Use
`npm run vectors:verify` for the same acceptance check without vector/readiness mutations. Both
commands accept `OKG_DATA_DIR` so rollback workflows can operate on an exact
target worktree.

After cross-surface acceptance and advancement of `catalog-current`/`catalog-previous`, retire older generation-qualified IDs while retaining those two verified namespaces:

```sh
RETAIN_GENERATIONS="$CURRENT_GENERATION,$PREVIOUS_GENERATION" npm run vectors:prune
```

Pruning refuses to start unless every retained generation is ready, writes `retiring` before deletion, waits for asynchronous deletions to become visible, and then records `retired` plus its deletion mutation IDs. Failed deletion remains auditable as `retiring`; it cannot silently appear retired.

## Serving and failure behavior

Every API request reads the live `data/manifest.json`. Semantic search runs only when D1 says that exact generation is ready, and every Vectorize query supplies that generation as its namespace. A manifest change immediately drops the in-memory static-data cache.

Generation mismatch, an incomplete index, Workers AI failure, or Vectorize failure returns HTTP 200 using current-generation static JSON with:

- `searchMode: "text-fallback"`
- `catalogGenerationId`
- `vectorGenerationId` (or `null`)
- `fallbackReason`

HTTP 503 is reserved for cases where the live manifest or the current static catalog required for fallback is unavailable. `/` and `/health` expose the same generation and mode state.

Static fallback is generation-bound rather than merely fresh-looking: each
dataset request is cache-busted by generation and artifact digest, the raw
bytes must match the SHA-256 in `data/manifest.json`, and the parsed item count
must match the manifest record count. Mismatched or mixed-generation data is
never served as a fallback.

## Tests

```sh
npm test
```

The suite is network-free and covers projections, identifiers, dataset/QID collisions, partial seeding, readiness gates, namespace isolation, mismatches, AI/Vectorize failures, static failure, and manifest-driven cache invalidation.

## Readiness across embedding profiles

An embedding profile identifies the exact model, dimension count and physical
Vectorize index. `src/vector-readiness.js` supplies the same scoped SQL to the
Worker, seeder, reuse lookup and pruning script.

For backward compatibility, `vector_generations` remains authoritative only for
`@cf/baai/bge-base-en-v1.5` / 768 / `okg-catalog`. These legacy identity constants
must never change when the active model changes. Existing rows are neither copied
nor reinterpreted, and an old Worker can still read its original readiness state.
Every other profile uses `vector_profile_generations`, keyed by profile and
catalog generation. Migration `0002_vector_profiles.sql` adds these tables without
changing or deleting old records. A profile registry prevents different models or
dimension counts from sharing one physical index; use a separate index for each.

Apply migrations and run `vectors:provision` before first use of a new profile.
Provisioning registers its identity before any Vectorize metadata writes. A ready
row is verified without rewriting its vectors or readiness; failure does not provision, reseed or adopt a row from
another profile. A missing schema makes verification fail closed and the Worker
use text fallback. Pruning requires ready retained generations in the selected
profile, accesses only that physical index, and updates only its readiness rows.

For a future rollout, the Worker configuration, shared embedding constants and
seeding index must agree. `VECTORIZE_INDEX_NAME` overrides the scripts' index only;
it does not change the deployed Worker binding. Bootstrap and verify the previous,
baseline and candidate catalog generations for the chosen profile before switching
traffic. Rollback requires the matching Worker/index configuration and verified
vectors for the target catalog; keeping old D1 rows alone is not enough. Do not
remove the old index until the rollback and account-wide capacity plan permits it.

Profile support alone does not authorize a model migration. Future switches still
require inventory, capacity, model-quality and rollout checks. The current resume
keeps the original model and index, verifies both retained generations, and uses
the usage safeguards below.

## Semantic usage safeguards

The Worker reserves an atomic D1 allowance before calling AI or Vectorize:
1,000 semantic search attempts per UTC day across profiles and endpoints, with
20 attempts per client per minute. Queries longer than 512 characters use text
fallback. Missing counters, D1 failures and exhausted allowances also fall back
to the current text catalog without calling either paid search service. Client
identifiers are daily SHA-256 hashes of Cloudflare's connecting IP, not raw IPs.
Repeated embeddings are cached per Worker isolate for five minutes (128 entries);
the daily reservation still applies to every Vectorize search. Failed requests
and client-throttled requests are not refunded, so limits fail conservatively.

Seeding reserves at most 5,000 input texts per UTC day, including every retry.
Representative verification queries have a separate 200/day allowance. Seed
budget exhaustion fails the candidate before it can be marked ready. Generation
and vector verification remain immutable, but usage counters advance for paid
verification queries. Migration `0003_semantic_usage.sql` creates these counters;
provisioning also creates them and removes counter rows older than seven days.
The public Worker never creates a missing table on demand.

These are operation ceilings for these code paths, not a hard cap on the entire
Cloudflare bill. They do not cover unrelated Workers, other scripts or other
Cloudflare products. Keep account spending controls enabled. Do not bypass a
budget failure by resetting counters or changing the date; use text fallback
and retry after the next UTC day. The limits are code-reviewed constants rather
than URL or environment overrides.

### Visibility delays during publication

Vector visibility and cleanup allow 10 minutes without progress, extended by
verified progress up to a hard 20-minute limit per phase. Configure these with
`VECTOR_VERIFY_TIMEOUT_MS` and `VECTOR_VERIFY_MAX_TIMEOUT_MS`. Reads have bounded
request timeouts. Publication still requires every expected vector, exact
inventory, and representative semantic queries. No partial index is accepted.

Structured logs record accepted upsert mutation IDs, submitted counts, visibility
progress, remaining cleanup counts, and elapsed time. Cleanup failures are logged
as `vector-cleanup-failure`; retirement preserves the original `failure_reason`
in D1 instead of replacing it with a cleanup error. A successful later cleanup
does not erase the original publication failure.
