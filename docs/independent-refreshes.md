# Independent refreshes and coordinated publication

Resource, software and jobs acquisition run independently. Only the coordinated
publisher commits production data to main and deploys the site/API/search stack.
Task 50 retains contextual classification APIs; the API-free review queue is Task 51.

```mermaid
flowchart LR
  B[Combined resources/software/jobs refresh 06:17 UTC] --> R[Resource refresh]
  B --> S[Software refresh]
  R --> RS[Immutable resource snapshot]
  S --> SS[Immutable software snapshot]
  B --> J[Jobs refresh]
  J --> JS[Immutable jobs snapshot]
  RS --> P[Pin snapshots and code]
  SS --> P
  JS --> P
  M[Manual publication] --> P
  P --> A[Reconcile registries and stored tag projections]
  A --> V[Validate data and page membership]
  V --> D[One serialized site/API/vector publication]
  D --> L[Live checks then advance generation pointers]
```

Use **Refresh Resources Software and Jobs** (`refresh-catalog-data.yml`) to update all three datasets. It starts the three refresh jobs in parallel, and successful completion requests publication after they finish. The nightly 06:17 UTC schedule (00:17 Costa Rica) uses this combined action. Scheduled starts may be delayed by GitHub; there is no separate publication recovery cron. Individual resource and software actions remain available for a single-dataset retry; they no longer have separate staggered schedules. All three dataset refreshes also support manual dispatch. Resource/software workflows use
existing per-request Wikidata retry limits and a 90-minute overall cap. Jobs retain
source-specific budgets, bounded parallel fetches, last-good source evidence,
manual single-source/force/dry-run controls and a 180-minute cap. A failed source
can coexist with successfully refreshed sources in one complete jobs snapshot.
When some selected sources fail, the final jobs step records a warning and a step
summary naming the count, and the refresh still succeeds so publication proceeds
with the validated snapshot, provided all other required steps succeed. Failed
sources keep last-good postings where available; sources without prior data remain
isolated failures. Sources not yet due for refresh may retain their existing data
without being counted as failures. The gate fails for missing or invalid counts,
zero selected sources, or failure of every selected source (`.github/workflows/scripts/jobs_source_failure_gate.py`).
Refreshes have separate non-cancelling concurrency groups. They acquire no deployment
lock and never push generated data to main.

## Embedding outages during publication

Routine publication and automatic rollback accept API/MCP text fallback only when
its reason is `embedding-error` and both reported generation IDs match the verified
catalog. This keeps a temporary query-embedding outage from rejecting otherwise
complete data. Accepted fallback is logged explicitly. Vector inventory/readiness,
page checks and generation matching remain mandatory; vector errors, missing
indexes and API failures are not accepted. Candidate vector preparation must still
succeed before Pages deployment. An exhausted quota during vector preparation can
therefore still delay a genuinely new catalog. Explicit semantic bootstrap remains
strict because its purpose is to verify semantic search itself.

## Snapshot contract and ownership

`refs/heads/dataset-snapshots/{resource,software,jobs}` point to Git commits containing
only one dataset's JSON/RDF output, its vocabulary context, and (for catalog datasets)
proposed URI reservations and legacy classifications. `snapshot.json` records schema,
dataset, generating code commit, retrieval/completion time, all file checksums,
effective content digest and immutable snapshot ID. Each new commit descends from
the previous snapshot. A fast-forward push rejects stale competing writers; never
force-push these refs. Git history is the durable retention/rollback archive, with
no dependence on expiring Actions artifacts or caches.

The publisher fetches all refs then pins concrete commit IDs once. It rejects
partial bundles, checksums that fail, stale classification evidence, duplicate
identities, unsupported schema versions and data crossing dataset boundaries.
It owns combined URI/page registries, cross-dataset recommendations, vocabulary
projections, curated assignment projections and manifests. Established URI
reservations cannot be reassigned; conflicting proposals fail with diagnostics.
Current main-branch reviewed decisions take precedence over proposed cache values.
Already-consumed snapshots do not overwrite subsequent reviewed data edits.

The first cutover uses the checked-in last-good dataset wherever no snapshot ref
exists. Thereafter refreshes hydrate their last-good inputs directly from the
independent refs; they do not wait for site publication. Jobs use those validated
catalogs to build their vocabulary. No job refresh or publication queries Wikidata.

`data/dataset-provenance.json` identifies pinned snapshots. `data/publication-inputs.json`
records effective dataset and release-code digests. Individual snapshot retrieval
ages appear in assembly logs. Retrieval timestamps may precede publication start;
the manifests retain actual source times rather than falsely claiming a new fetch.
Failure summaries remain in the originating Actions run and source diagnostics.
Age alone never blocks unrelated releases. Integrity/semantic incompatibility does.
Source evidence timestamps are never renewed during assembly; explicit expired
job postings become inactive in both RDF and JSON.

## Vocabulary and classification reuse

Unchanged source evidence reuses stored assessments, including completed empty
assessments, even when the vocabulary grows. Labels and catalog page links update
from stored RDF without source scraping or model calls. Compatibility checks compare
assigned identities, dimension, definition/scope and hierarchy, not a global version.
Changed meaning or removed assigned terms require explicit reviewed decisions in
`curation/tag-decisions.ttl` for rejections; accepting a changed meaning requires an exact-transition approval in `curation/tag-semantic-reviews.json`. Publication fails with the affected subject/target
rather than presenting an invalid assignment. Reviewed rejections/corrections
survive refreshes. Classification method/model/evidence-version changes and changed
source text invalidate reuse. Existing attribution remains attached to reused results.
An older human decision does not approve a later semantic change. Each transition
approval is a JSON array entry with `subject`, `target`, `fromSemantics`,
`toSemantics`, `state: "approved"`, `reviewedBy` and `reviewedAt`. The two hashes are
`shared_tags.digest(shared_tags.term_semantics(term))` for the old and new term.
Only add one after reviewing the affected source evidence. Removed targets require
rejection or replacement; a transition approval cannot resurrect a removed term.
Changes to matching policy or prompts must bump the classifier's `METHOD` (or
`EVIDENCE_VERSION` for evidence rules) to invalidate prior assessments explicitly.
A new catalog entry cannot take over an existing tag identity for the same Wikidata ID.

Legacy software-type classification and contextual classification still run on
uncached inputs. Each dataset has its own disposable response cache, with accepted
assessments also recovered from durable RDF on a cache miss. Do not clear the cache
as a substitute for fixing evidence or compatibility failures.

## Publication and recovery

Before pinning snapshots, the publisher waits for active, queued or waiting resource/software refreshes and combined batches on the default branch. A 30-second quiet check catches separately dispatched companion refreshes. API failures and a 90-minute wait timeout stop publication rather than choosing potentially stale inputs. Standalone jobs and explicit semantic bootstrap retain their existing behavior.

Every trusted refresh completion requests assembly, even if some source operations
failed. Manual/code-only releases and daily recovery use saved data. Effective
content comparison deduplicates requests before any deployment or vector/API
mutation. Code changes participate in that comparison. The deployment queue never
interrupts an active release; arrivals during a deployment request a follow-up
that pins the newest refs when it starts. Redundant queued requests become no-ops.
A concurrent main-branch update makes the normal fast-forward commit push fail;
no rebase or force-push mixes unvalidated code into a pinned generation. Dispatch
publication again on current main to retry.

Publication retains exact-commit API deployment, generation-specific vector
readiness checks, Pages checks, atomic generation-tag advancement, automatic
failure rollback and manual `deploy.yml` rollback. Never retarget immutable
`catalog-generation/*` tags. Rolling back changes production pointers, not dataset
snapshot history. A subsequent publication can retry the latest snapshots.

Recovery steps:

1. Inspect the failed refresh or publication phase, snapshot IDs and source counts.
2. Retry only the affected refresh (jobs can target a source). Last-good refs remain
   usable while failures are investigated. Successfully cached classifications survive.
3. For a vocabulary incompatibility, review affected assignments and commit the
   maintained vocabulary/decisions; do not bypass the compatibility check.
4. Dispatch `Publish Catalog Generation` to retry assembly/deployment from saved data.
   The explicit semantic initialization input remains available for search repair.
5. For a production regression, dispatch `deploy.yml` with the previous immutable
   generation. Confirm site/API/vector generation consistency before another release.

## Work reuse and diagnostics

Cross-dataset related links are computed once by the publisher, not by each
independent refresh. HTML is rendered once after final membership and tag-link
projection, and byte-identical pages are retained. Vector generation seeding remains
unchanged: ready generations are reused by `vectors:ensure`; a genuinely new
release gets its own verified namespace. Reusing embeddings across different
namespaces is deliberately deferred until its invalidation and consistency can be
proved. There is no second indexing pipeline introduced by the split.

Actions records each acquisition/classification/build/deploy phase duration.
Snapshot CLI phases additionally emit elapsed seconds; classification reports
processed/uncached/reused records; page generation reports generated/reused counts.

## Wikidata query service endpoint (WDQS v1 / v2)

Refreshes query `https://query.wikidata.org/sparql` (WDQS v1, Blazegraph) by
default. Wikidata's QLever-based WDQS v2 is at
`https://query-next.wikidata.org/sparql`; v1 is supported until 30 June 2027
(see Wikidata:SPARQL_query_service/WDQS_backend_update). To refresh from v2, set
the repository variable `WDQS_URL` to the v2 URL; the resource and software
refresh workflows pass it to `fetch_data.py`. An empty or unset value keeps v1.

QLever evaluates an `OPTIONAL` block containing a variable predicate
(`?statement ?property ?value` with a `FILTER`) on its own, over the whole graph,
and times out. For v2 and custom endpoints, release and detail queries are sent as several
parts (`release_metadata.queries`, `detail_metadata.queries`) whose rows parse
exactly as the single query did; each part is required, and any failed part
fails the refresh. The default v1 endpoint retains its single queries, avoiding
additional requests and inter-part pauses. `run_wdqs_query` also rewrites integral `xsd:decimal` values
(`2580.0` from v2) to the v1 form (`2580`) so digests do not change with the
endpoint.

## Guarded semantic search resume (2026-12-07)

`EMBEDDINGS_PAUSED=false` is set in the publication workflows and API Worker configuration. Semantic search uses the existing bge-base model (768 dimensions) on `okg-catalog`, with verified current and rollback generations. The smaller model performed worse in the targeted retrieval comparison and was not adopted.

The earlier pause followed Workers AI quota exhaustion from embedding every record for every generation. Seeding now copies vectors with unchanged text and embeds only new or edited records. D1 usage budgets bound searches, seed attempts (including retries), and representative verification queries; unavailable or exhausted search budgets return current-catalog text search. These operation limits are not a whole-account dollar cap.

Homepage publication uses current, usage-guarded vector tooling with its staged catalog data. The publication verifier permits explicit usage-guard fallback only when catalog and vector generations still match. It continues to reject stale or missing vector generations.

For an emergency pause, set `EMBEDDINGS_PAUSED=true` in `api/wrangler.toml` and all three publication workflows, then deploy the Worker. Text search continues against the current catalog. Verify retained generations before resuming.

## Related-resource discovery fallback

Related recommendations rank direct relationships first, then independently
supported graph connections, then shared subject domains or software types.
Resource pages can fill remaining slots with the same maintained resource type
(e.g. Knowledge Graph, Ontology or Taxonomy), labeled `Same resource type: …`.
This last tier uses explicit RDF types declared as resource subclasses in
`ontology.ttl`; it excludes the abstract Resource class and Software. It does not
turn creator-only matches into qualifying software recommendations. All candidates
must still have published pages, and the maximum remains five suggestions.
Regenerating these links requires the full Publish Catalog Generation action;
`ui_only` does not rebuild recommendations.

## Pull-request validation

Full CI treats the PR checkout as maintained inputs, not as a sealed publication.
It pins `catalog-current` to a commit and verifies both published manifests before
building anything. `scripts/ci_catalog.py` then creates a disposable worktree at
the PR revision, checks the input RDF/JSON and classification evidence, and runs
the existing assembly and page-generation pipeline over the checked-in datasets.
No source refresh, classification API call, publication, or ref update occurs.
Offline page generation retains only verified, unchanged page membership from the
published baseline; new or changed homepages still need live verification during
publication. Candidate validation runs before its new manifests are sealed.
Regression, jobs, API, and MCP tests run in this consistent candidate, followed by
catalog, classification, and manifest checks. Source checkout files and published
snapshot files remain unchanged. UI/homepage-only validation keeps its own path.


Readiness now distinguishes model, dimensions and physical index (see
`api/README.md`, "Readiness across embedding profiles"). The original
bge-base/768/okg-catalog profile retains its legacy readiness table for rollback;
other profiles use separate, composite-keyed records. Worker readiness, seeding,
reuse lookup and pruning share this selection. No old readiness is automatically
adopted by a new index. A future model switch must provision and verify all retained
catalog generations in that profile, budget old/new storage overlap, and preserve
a verified rollback path before switching traffic. The guarded resume keeps
the existing model and index.


Semantic search and seeding now have separate atomic daily usage allowances
(`api/src/semantic-budget.js`). Exhausted public-search allowances use current
text fallback. Exhausted seeding allowances fail candidate preparation, preserving
existing ready generations and publication rollback; retries cannot bypass the
allowance. Usage counters are separate from immutable generation readiness.
These controls supplement product spending limits, not an account-wide invoice
cap. See the API README for concrete limits and failure behavior.

## External scheduler preparation

A separate, disabled Cloudflare scheduler is maintained in
[`scheduler/`](../scheduler/README.md) for issue #586. It can dispatch the existing
combined refresh and reconcile daily attempts without changing acquisition or
publication. The optional `scheduler_key` input identifies its runs; ordinary
manual runs leave that input empty. The current GitHub cron remains the active
schedule until a reviewed cutover removes it and activates the Worker. Deployment,
credential provisioning, duplicate handling, verification and rollback are covered
in the scheduler's runbook; merging the preparation does not activate it.
