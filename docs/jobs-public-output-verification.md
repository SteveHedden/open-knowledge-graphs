# Verify jobs public outputs

This change removes rejected (`not_match`) postings from `jobs.json` and
`jobs.ttl`, and raw source responses from `data/jobs/` and the Pages output.
It does not make diagnostic data confidential: source snapshots are downloadable
GitHub Actions artifacts, and Actions caches can be accessed by workflows from
fork pull requests. Do not put secrets or confidential records in either.
The historical cache key contains `private`; that name provides no access control.
Identity history still includes rejected-record identifiers, URLs, and locations.
Previously committed data remains in Git history.

## Before merging

Run the fixture-based smoke test from the repository root:

```sh
python -m pytest jobs/tests/test_live_pipeline.py -k public_snapshot_smoke -q
```

It builds a real jobs snapshot from local fixtures, promotes into a temporary
public directory containing old raw data, checks the raw directory is removed,
restores runtime with and without cached source evidence, refreshes again, and
checks stable public IDs and JSON/RDF filtering. It uses no live source requests,
GitHub cache writes, dataset storage, or deployment. CI runs it in the jobs suite.

Additional failure-path coverage:

```sh
python -m pytest jobs/tests/test_live_pipeline.py jobs/tests/test_task42_remaining_sources.py -k 'fetch_mapping_or_validation_failure or atomic_public_directory_promotion or final_failure' -q
```

A branch dispatch of Update KG Jobs Data is not a pre-merge smoke test: its job
runs only on main. A main-branch dry run still writes diagnostics/cache and skips
promotion, sealing, and snapshot storage. It cannot verify those skipped stages.
The local smoke test does not prove GitHub cache-service restoration; inspect
cache hit/miss and artifact steps in the first normal post-merge refresh, then
verify published JSON/RDF and the removal of raw data after catalog publication.
