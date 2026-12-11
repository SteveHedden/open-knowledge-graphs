# Catalog validation and publication performance

This change combines the fixes reviewed in #644 and #645 with follow-up work for
#643 and #572. It changes local computation and test execution; it does not skip
catalog validation, page admission, manifest verification, or live rollback checks.

## Changes

- Cache parsed tag decisions by file content. Callers receive independent rows.
- Cache vocabulary construction by every input file's content and repository
  location. Return a deep copy; retain at most two cache entries. Same-mtime edits,
  removed inputs and changed page membership invalidate the cache.
- Use a small catalog in the job-assessment reuse regression test. The test still
  checks unchanged replay, changed source text, admission changes, unrelated
  catalog additions and original catalog preservation. Full-catalog validation
  remains in CI.
- Use the #644 sampled aggregator fixture for pilot tests, retaining the explicit
  full-snapshot SHACL/determinism test. Run all jobs tests on four workers grouped
  by file, so tests sharing module fixtures stay together.
- Run the regression directory with pytest, serially. This includes both unittest
  classes and plain-function tests; the old unittest command missed the latter.
- Fetch the PR checkout, exact comparison commit and `catalog-current`, rather
  than all repository history, for validation. The release/rollback publisher's
  history handling is unchanged.
- Record a separate `pageCodeDigest`. All Python helpers, vocabularies, validation
  policies, source/ontology configuration and detail analytics remain dependencies.
  Homepage UI, API, MCP and workflow-only changes no longer invalidate page reuse.
  Older manifests without this key safely miss the cache once.
- After assembly, reuse its shared projections when both QID-to-slug maps are
  identical. Added/removed/remapped pages still force projection. Standalone page
  generation retains reprojection unless explicitly passed
  `--reuse-assembled-projections` after assembly.
- Retry known failed access URLs after 7, 14 and then 28 days instead of on every
  publication. Successful checks reset failure history. Unknown/new URLs and
  documentation fallback chains still require admission checks. A deferred failed
  URL never admits a new page. Reviewed unrelated-content findings remain locked.

## Local validation

Frozen baseline: `e331c825a30f79d3e205fb919fa2b5f269a2d675`, using its saved
resource/software/jobs inputs. No Wikidata acquisition, classification API call,
GitHub Action, deployment, vector update or live request was needed for the
publication rehearsal. Link-check regressions use a local HTTP server.

Measured on the same local machine (not GitHub-hosted runner promises):

| Check | Result |
| --- | --- |
| Job-assessment reuse regression | 220.26 seconds before; 4.02 seconds after |
| Vocabulary construction, 3,939 terms | 6.363 seconds cold; 0.057 seconds cached; identical values |
| 200 decision loads | 1.209 seconds uncached; 0.017 seconds cached |
| Full jobs suite, four workers | 480 passed, 20 skipped in 88.35 seconds |
| Final complete regression suite | 513 passed, 17 skipped, 4,289 subtests in 187.88 seconds |
| First assembly classification phase, 4,845 records | 99.937 seconds before; 67.514 seconds after |
| Unchanged-membership second classification pass | Omitted; the baseline performs it again |
| Link checks scheduled for the frozen catalog | 127 before; 1 after (known-failure backoff; checks disabled in the offline rehearsal) |
| Offline catalog rehearsal | Passed catalog, shared-tag and final manifest checks |
| Existing canonical pages and redirects | All 1,991 files byte-identical to the saved baseline and the old-code build |
| Old/new output parity | Normalized resource, software, jobs and page-membership JSON all match |

These are component measurements. Some runs overlapped other local checks; do not
sum them into a promised end-to-end speedup. Network latency, hosted-runner speed,
Vectorize visibility and Pages delivery are not measured by an offline rehearsal.

## Reproduce

Use separate clean checkouts for the baseline and candidate. Install root and jobs
requirements. For the jobs command, pytest-xdist is included in jobs requirements.

```sh
python -m pytest tests -q --durations=10
python -m pytest jobs/tests -q -n 4 --dist loadfile --durations=10
python scripts/ci_catalog.py prepare \
  --destination /tmp/okg-performance-candidate \
  --published /path/to/verified-published-checkout \
  --baseline-ref BASE_COMMIT
```

The destination must not exist. The rehearsal verifies the saved baseline first,
then builds a disposable worktree with link requests disabled. It never publishes.
For comparable full-run timings, run baseline and candidate serially on the same
machine with the same data, and retain per-phase logs and output comparisons.

## Release verification

The first combined hosted validation should target **under 25 minutes**, compared
with 45m38s for PR #654's recorded run. This is an initial target, not a measured
hosted result. Record phase times before declaring #643 complete. Keep #572 open
until a successful live publication measures the effect on the actual publisher.
Known successes still expire after seven days; a wholly separate scheduled external
link-health service is not introduced by this patch. New/changed URLs may therefore
still wait for bounded network admission checks. Pages/Vectorize service waits are
unchanged.
