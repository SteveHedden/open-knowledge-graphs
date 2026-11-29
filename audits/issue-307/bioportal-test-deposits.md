# Issue 307: BioPortal test deposits

## Approved changes

Local exclusions only; Wikidata unchanged:

- Q138494034 Group 4-Data Science in Practice: BioPortal G4-DSIP describes a group Data Science in Practice deposit, SKOS, example.com namespace, two classes and 27 individuals. Classroom-exercise scope decision.
- Q138494050 opd_test: BioPortal OPDT explicitly describes "opd test for group 2", SKOS, example.com namespace, two classes and six individuals.

Sources: https://bioportal.bioontology.org/ontologies/G4-DSIP and https://bioportal.bioontology.org/ontologies/OPDT .

## Further inspection

Downloaded and inspected KGX nodes from NCBO's public KG-BioPortal release links on the following pages:

- https://ncbo.github.io/kg-bioportal/graphs/resource/TEST-M4M20-PAV/ : vocabulary title/description are placeholders; subject 1 has definition "some definition". User approved local exclusion as a template/test deposit; implemented.
- https://ncbo.github.io/kg-bioportal/graphs/resource/DSIP2324_DEMO/ : scheme describes itself as a template for Leiden Institute of Advanced Computer Science buildings and courses, in example.com/LIACSVocab. User approved local exclusion as an educational demonstration; implemented.
- https://ncbo.github.io/kg-bioportal/graphs/resource/TESTEX/ : actual biomedical schema content includes drugs, diseases, clinical studies, targets, and references. Subsequent artifact comparison and publisher evidence resolve this as an example deposit; see decision below.
- https://bioportal.bioontology.org/ontologies/RGD : summary-only listing, no submissions or metrics verified. Subsequent NCBO no_submission evidence supports the approved local hold below.

Direct BioPortal access to several pages encountered security blocks. NCBO transformations establish artifact content, not independent licensing or production use. Node totals include vocabulary predicates and must not be represented as domain-concept counts.

Changes require merge and normal resource refresh/publication before live disappearance. No manual refresh or publication dispatched.

## Final approved decisions

- TESTEX Q138494057 and TEST_A Q138494641: exclude locally. BioPortal TEST_A describes "an example ontology created by owlready2 python library". Compared downloads from NCBO release data-2026.09.14-32: all 103 node records match after removing provided_by; all 124 edge records match after removing primary_knowledge_source (provided_by also excluded). This demonstrates matching transformed content, not byte-identical original OWL files. Biomedical terminology alone did not establish independent reusable-project identity.
- RGD Q138494092: local admission hold, implemented via existing SourceExclusion mechanism. Official NCBO page reports no_submission and no KGX artifact. Reconsider when a usable semantic artifact and identity documentation are available. No claim of spam or fictitious identity.

Sources: https://bioportal.bioontology.org/ontologies/TEST_A ; https://ncbo.github.io/kg-bioportal/graphs/resource/TESTEX/ ; https://ncbo.github.io/kg-bioportal/graphs/resource/TEST_A/ ; https://ncbo.github.io/kg-bioportal/graphs/resource/RGD/ .

Seven local decisions in this PR: six example/exercise/template exclusions and one admission hold. No upstream edits.
