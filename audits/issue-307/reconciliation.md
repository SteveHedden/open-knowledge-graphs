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

## Three source-reviewed identities

Approved as one batch on 2026-11-28:

- **GeneOntologyGraphDB (Q138493831)** is software that builds a Neo4j database from Gene Ontology terms. The [source](https://github.com/nachocab/geneOntologyGraphDB) contains the importer and input data, rather than a published populated knowledge graph. Changed P31 to semantic web software and added its source repository; verified [revision 2575885296](https://www.wikidata.org/wiki/Special:Diff/2575885296). Prepared a first-import software review assigning Knowledge Graph Construction and Life sciences from the exact description. No license or release was inferred.
- **FirstOntologyForUMMS (Q138494501)** remains an experimental ontology. The [archived representation](https://ncbo.github.io/kg-bioportal/graphs/resource/UMMS/) contains hospital, encounter, diagnosis and enterprise-data concepts. Corrected P31 from knowledge graph to ontology; verified [revision 2575885300](https://www.wikidata.org/wiki/Special:Diff/2575885300). An accepted review clears the stale admission flag and preserves existing supported assignments. No production deployment or license is asserted.
- **Experimental Ontology / EXON (Q138494474)** is described by its [BioPortal record](https://bioportal.bioontology.org/ontologies/EXON) as a Protégé upload-compatibility experiment. Corrected P31 to ontology; verified [revision 2575885304](https://www.wikidata.org/wiki/Special:Diff/2575885304). Added a narrow source exclusion from ordinary resource results. This does not exclude instructional ontologies generally.

Validation: both new immutable reviews passed SHACL and the production review importer, including hashes, vocabulary, exact evidence and correction compatibility. Production review selection marks both complete without findings. Existing review triples are preserved. Production source-policy loading confirms EXON is excluded and UMMS is not. The snapshot manifest is refreshed without advancing the source retrieval timestamp.

The Wikidata changes are verified; catalog changes await merge, normal refresh and publication. Verify GeneOntologyGraphDB's software page and first-import classification, UMMS retention, and EXON removal after that refresh. No refresh workflows were manually dispatched. This batch leaves 57 resource findings requiring review in the original cohort; issue #307 remains open.
