# Updating homepage highlights

Edit `site/featured.json`. Array order is display order. Select five resource and
five software QIDs from the live catalog and update `reviewedOn`. Optional badges
are `release`, `metadata`, and `popular`. Each badge may appear at most once per
column; other cards remain unbadged. Jobs update automatically.

Merge the edit, then run **Publish Homepage** on `main`:

```sh
gh workflow run publish-homepage.yml --ref main
```

Homepage publication does not refresh data, generate search indexes, copy vectors,
call Workers AI, deploy the API, or change the catalog generation. It preserves
`data/manifest.json` byte-for-byte. No Cloudflare credentials are needed.

The publisher pins `catalog-current`, or `homepage-current` when its catalog and jobs
manifests are byte-identical to that catalog. It overlays only `index.html`,
`app.js`, `style.css`, `featured.json`, and `contribute.js`, plus `about.html` and `og-image.png` when present, validates the selected
IDs, updates asset cache keys, and checks every other deployed file's checksum.

`homepage-manifest.json` identifies the immutable base catalog by manifest hash
and generation ID and records the current hashes of the five homepage assets.
The core manifest continues to describe the original catalog snapshot; the
homepage manifest explicitly supersedes only those five asset hashes. Verification
checks both contracts and rejects changes to catalog data, detail pages, jobs,
or any other file. A full catalog build seals current assets normally and removes
the independent homepage manifest.

GitHub Pages requires uploading the complete site artifact, so the publisher still
packages the verified baseline, but performs no catalog rebuild. It retains the
previous complete artifact for rollback. After live asset and catalog checks pass,
it atomically records `homepage-release/<run>-<attempt>` and `homepage-current`.
Catalog tags remain untouched. Full catalog publication includes merged homepage
edits normally; an older homepage ref cannot override a newer catalog generation.

The shared `repository-publication` lock serializes homepage and catalog releases.
API deployments belong to the API/full-catalog workflow, not this publisher.

Automatic catalog rollback pins the same compatible `homepage-current` commit
before publication and checks its homepage assets against the live site. A failure
before the candidate Pages deployment does not redeploy Pages. If Pages deployment
was attempted, rollback restores that pinned complete site, including the newer
homepage, and verifies the homepage asset bytes as well as the catalog generation.

The optional About page is checksum-verified in the homepage overlay even when it
is new to the baseline. Existing five-asset releases remain valid. The scroll
cover and catalog theme use the production catalog directly, with no preview iframe.
