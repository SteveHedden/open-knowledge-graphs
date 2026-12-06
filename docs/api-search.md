# Compact API search

Catalog publication runs `scripts/build-api-search.mjs` before finalizing the
manifest. It derives search text using the same semantic projection as the
legacy API and writes checksum-covered indexes, optional filter metadata, and
small full-record shards under `data/api-search/`.

The Worker reads manifest counts for health, searches precomputed text, and
hydrates only the returned records. Search order, exact identifier matching,
filters and complete result metadata are preserved. Every index is tied to the
canonical dataset digest and count; shards are verified against the manifest.
Generation changes during hydration fail closed. Historical generations without
indexes still use the legacy loader for rollback compatibility.

Indexes are cached by content hash. Detail shards are read sequentially to bound
memory. The builder caps the total shard count at 31 so a maximum-size result
does not require one subrequest per record. No canonical data or evidence is
removed. Regenerate derived files rather than editing them.

For the initial rollout, dispatch Publish Homepage with `deploy_api=true`. This
stages the verified live catalog plus derived indexes and the homepage, captures
the existing Worker deployment, and restores both Pages and the Worker if live
verification fails. Ordinary homepage releases leave the Worker unchanged.
