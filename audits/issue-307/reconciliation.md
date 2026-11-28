# Identity review reconciliation — 2026-11-28

This resolves three software placement flags in issue #307 while preserving existing catalog membership and supported tags. The original reviews remain immutable; three new accepted reviews supersede their deferred decisions.

- **UniProt (Q905695)**: issue #127's final decision retains resource and software membership and removes only the unsupported Knowledge Graph Construction subtype. Retain Life sciences; do not force a software subtype.
- **National Library of Korea Linked Open Data (Q61095607)**: the same final decision in #127 retains both memberships. Retain Library & Cultural Heritage; do not restore the construction subtype.
- **Linked Open Vocabularies (Q39392701)**: issue #192 documents the registry/frontend identity and source repository. Retain the supported JavaScript assignment; the short dataset description does not justify a new functional subtype.

Sources: [#127](https://github.com/SteveHedden/open-knowledge-graphs/issues/127), [#192](https://github.com/SteveHedden/open-knowledge-graphs/issues/192), [LOV source](https://github.com/pyvandenbussche/lov).

Separately, Artifact Uprising (Q111916489) is a photo-products business, not an industry classification scheme. Removed only P31=Q2976602, verified revision [2575883128](https://www.wikidata.org/wiki/Special:Diff/2575883128), preserving every other statement. Evidence: [official company page](https://www.artifactuprising.com/about-us). Catalog removal awaits the normal resource refresh and publication.

Validation: all three results passed the production review importer (schema, content hashes, vocabulary, evidence and correction checks). The production review-selection function selects the new results as complete with no unresolved findings, unchanged assignments and no forced software subtype. RDF comparison verifies that existing review triples are preserved.

Publication is pending. No refresh workflows were manually dispatched. Issue #307 remains open for the remaining 61 resource findings and verification after publication.

## Example Ontology follow-up

**Example Ontology (Q138495020)** has an explicit final retain decision in [#125](https://github.com/SteveHedden/open-knowledge-graphs/issues/125): an instructional SKOS example covering patient categories and disabilities, not a clinically validated or production-ready terminology. Its generic test/example admission flag is therefore superseded by a new accepted review. Preserve the existing SKOS use and Healthcare domain assignments with their exact source evidence; preserve the original deferred review as history. This is reconciliation of an existing decision, not a general policy admitting all test deposits.

The follow-up passed the production importer and focused production review-selection check: complete status, no unresolved findings, unchanged assignments. It awaits merge and normal publication. No Wikidata edits or manual refresh workflows are required for this follow-up. The remaining resource findings requiring review decrease from 61 to 60 once this reconciliation is accepted.
