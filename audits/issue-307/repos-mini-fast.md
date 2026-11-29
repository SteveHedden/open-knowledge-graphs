# Issue 307: REPOS, MINI-FAST-1 and four unverified submissions

## Implemented local exclusions

- Q138494985 MINI-FAST-1 (mini fast test): inspected NCBO KGX artifact contains 12 nodes and 3 edges, including schema predicates. Only two nodes have labels: Gift books (Library of Congress) and Terms and phrases (FAST). The relationships connect the FAST concept to existing FAST schemes and a Library of Congress identifier. No independently documented reusable-resource scope established. Excluded locally; reconsider if distinct scope is documented. Not an exclusion of FAST or Library of Congress vocabularies.
- Q138494916 REPOS (repository): substantive academic repository model with students, lecturers, scholarly writing, theses, authorship and supervision relations. 22 transformation nodes and 21 edges. Original BioPortal metadata reports 5 classes, 7 individuals and 9 properties; all 5 classes lack definitions. The publisher description is only Repository OWL. No independent scope documentation identified. Excluded locally for insufficient standalone-resource documentation, not size, Indonesian terminology or a claim that it is fictitious. Reconsider when documentation establishes identity and intended reuse.

Sources: https://ncbo.github.io/kg-bioportal/graphs/resource/MINI-FAST-1/ ; https://ncbo.github.io/kg-bioportal/graphs/resource/REPOS/ ; https://bioportal.bioontology.org/ontologies/REPOS . Inspected transformed artifacts, not original OWL byte identity. No license inferred.

## Four records remain unchanged

- Q138494731 naava / KUSIIMA
- Q138494773 wsm24 / LIBRARY
- Q138495024 May / M
- Q138495025 mm / MM

NCBO snapshot attempted 2026-10-01 reports no_submission for all four. Current original summary pages return access challenges (403); direct BioPortal submissions API returns 401 requiring an API key. Search did not establish current submission availability. Historical snapshot absence plus retrieval failure is insufficient to assert current absence. These four therefore remain unresolved and are NOT added to the exclusion list. This narrows the preliminary all-six recommendation.

Next verification: inspect the current BioPortal submission lists in an accessible browser or authenticated API; obtain any available ontology and identity documentation before deciding. Do not infer test status from the names.

No Wikidata edits. No manual refresh/publication. Exclusions take effect only after merge and resource refresh/publication.
