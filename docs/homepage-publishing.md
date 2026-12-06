# Updating homepage highlights

Edit `site/featured.json`. The array order is the display order. Select exactly
five resource QIDs and five software QIDs already present in the live catalog.
Optional badges are `release`, `metadata`, and `popular`. Update `reviewedOn`.
Jobs continue to show the five most recent eligible postings automatically.

Commit/merge the file, then run **Actions → Publish Homepage → Run workflow**
on `main` (CLI: `gh workflow run publish-homepage.yml --ref main`).
No catalog refresh is needed. Regular catalog publication also includes this
file, so data refreshes do not reset the editorial selection.

The publisher uses a shallow checkout and the last live-verified catalog tag.
It overlays only index.html, app.js, style.css, featured.json, and contribute.js, validates the
selected IDs, updates cache keys, and checks every other public file's checksum.
Previously archived private working files are excluded under the current
publication privacy policy. It does not generate detail pages, recompute
recommendations, scrape sources, redeploy the API, or push to main.

The existing generation contract includes UI hashes. A homepage release therefore
still produces a new manifest and registers that generation with the existing
API/vector tooling; the catalog payloads remain byte-identical. A shared lock
serializes it with catalog publication. Live asset checks, catalog/API smoke
checks, immutable release tags, and automatic Pages rollback are retained.

The verified release commit lives under `catalog-generation/<generation>` and
`catalog-current`; it need not be on main. Changes to main during the build
cannot reject a publication commit. A subsequent full catalog build includes
the latest main homepage configuration normally.
