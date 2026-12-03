# Maplib → fastrdf review — issue #369

Reviewed 2026-12-02. Update the existing software identity Q140704881; do not create a second resource. The maintainer README explicitly calls fastrdf the continuation of Maplib, and the migration guide documents package/import/namespace changes. Fresh Wikidata name and exact URL searches found no fastrdf duplicate; MapLibre search results are unrelated mapping software and Q125554365 is the Maplib research paper. Live OKG has one matching Maplib entry.

## Verified sources

- [Maintainer README, pinned commit](https://github.com/DataTreehouse/fastrdf/blob/7c116cb2d7adeefb822cf0e37493ad27cb575e12/README.md)
- [Official migration guide](https://datatreehouse.github.io/fastrdf/migration.html)
- [Current documentation](https://datatreehouse.github.io/fastrdf/)
- [Package release 0.30.0](https://pypi.org/project/fastrdf/0.30.0/)
- [GitHub release 0.30.0](https://github.com/DataTreehouse/fastrdf/releases/tag/v0.30.0)
- [License for release 0.30.0](https://github.com/DataTreehouse/fastrdf/blob/v0.30.0/LICENSE)

The announcement shortlink resolves through a LinkedIn interstitial identifying https://www.data-treehouse.com/docs#overview. The resource-specific documentation above is the preferred access URL. PyPI identifies the new official repository. That public repository provides documentation and skills; this review does not assert that it contains the full library implementation.

## Licensing and release scope

fastrdf 0.30.0 declares BUSL-1.1, not an open-source license. The full package includes features previously distributed in Maplib Enterprise Edition. The license's additional production-use grant has conditions for individuals' personal noncommercial use and accredited educational institutions' own teaching/research; other production use requires commercial terms. Link the exact license for conditions rather than equating a single package or free installation with unrestricted use. The license specifies a later Apache conversion; no current Apache license is asserted for fastrdf 0.30.0.

The historical Apache License 2.0 statement qualified for Maplib 0.18.12 is preserved. New BUSL-1.1 is a qualifier on the 0.30.0 release statement and a preferred P275 statement explicitly qualified for version 0.30.0, so the existing detail-page machinery can display it with its version scope and avoid a resource-wide Schema.org license claim.

PyPI's first 0.30.0 distribution was uploaded December 1, 2026 (23:01 UTC); the GitHub release was published December 2 (05:02 UTC). The release-date qualifier uses the first public package distribution, with both sources recorded. This is a channel timing difference, not a fabricated unified timestamp.

The preferred, version-scoped P275 statement also supplies the catalog table’s truthy license field, preventing the old Apache-only table display. Full historical license statements remain in Sources and details.

## Wikidata changes

[Verified diff](https://www.wikidata.org/w/index.php?title=Q140704881&diff=2577156513&oldid=2576896594):

- English label becomes fastrdf; retain maplib RDF and add maplib as an alias.
- Prefer the new documentation homepage and official repository. Keep previous URLs and references; the former preferred DataTreehouse/maplib repository becomes normal rank.
- Add migration and PyPI documentation/access links.
- Add preferred version 0.30.0 with its publication date and BUSL-1.1 qualifier. The incorrectly still-preferred 0.4.8 release becomes normal rank; all historical releases remain.
- Preserve the existing supported description, types, uses, language statements, license statement, sitelinks and all unrelated claims. Read-back checks verified preservation except the two expressly reviewed rank changes.

## OKG behavior and validation

The existing QID-to-slug registry retains `/software/maplib/` despite the new label. No slug migration or new catalog item is needed. The frontend includes titles and aliases in its search matching; both fastrdf and maplib will be available after the normal publication pipeline imports the rename. Live search behavior remains a post-publication check.

Reassess the existing eleven classification assignments (including the primary RDF Data Mapping / ETL software type) against the unchanged, current-source-supported description, binding the new review to the renamed input. Do not discard supported tags because the title changed. Keep generated staging datasets out of the commit.

Local projection checks use the API-verified entity and the repository's release selector, license rendering and page eligibility rules. They verify 0.30.0 selection, version-scoped BUSL display, no unqualified Schema.org license, working documentation access and the preserved canonical URL. They are not evidence that the live site has refreshed.

## Remaining closure checks

No manual Actions, refresh or deploy. After the scheduled refresh, verify the one existing QID displays fastrdf, searches under both names, retains `/software/maplib/`, uses the canonical links, selects 0.30.0, shows BUSL-1.1 scoped to that release, retains historical Apache information, and preserves its classifications. Keep #369 open until these live checks pass.

Newsletter consideration: this is a rename/continuation plus a packaging and license change, not an announcement that all capabilities became open source. No newsletter or external message was sent.
