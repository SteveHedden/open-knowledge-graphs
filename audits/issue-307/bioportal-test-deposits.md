# Issue 307: BioPortal test deposits

## Approved changes

Local exclusions only; Wikidata unchanged:

- Q138494034 Group 4-Data Science in Practice: BioPortal G4-DSIP describes a group Data Science in Practice deposit, SKOS, example.com namespace, two classes and 27 individuals. Classroom-exercise scope decision.
- Q138494050 opd_test: BioPortal OPDT explicitly describes "opd test for group 2", SKOS, example.com namespace, two classes and six individuals.

Sources: https://bioportal.bioontology.org/ontologies/G4-DSIP and https://bioportal.bioontology.org/ontologies/OPDT .

## Further inspection — proposals only

Downloaded and inspected KGX nodes from NCBO's public KG-BioPortal release links on the following pages:

- https://ncbo.github.io/kg-bioportal/graphs/resource/TEST-M4M20-PAV/ : vocabulary title/description are placeholders; subject 1 has definition "some definition". Recommend local exclusion as a template/test deposit; not yet applied.
- https://ncbo.github.io/kg-bioportal/graphs/resource/DSIP2324_DEMO/ : scheme describes itself as a template for Leiden Institute of Advanced Computer Science buildings and courses, in example.com/LIACSVocab. Recommend local exclusion as an educational demonstration; not yet applied.
- https://ncbo.github.io/kg-bioportal/graphs/resource/TESTEX/ : actual biomedical schema content includes drugs, diseases, clinical studies, targets, and references. Preserve pending identity/documentation review; the name test1 alone is insufficient for exclusion.
- https://bioportal.bioontology.org/ontologies/RGD : summary-only listing, no submissions or metrics verified. No exclusion or upstream reclassification applied without stronger evidence.

Direct BioPortal access to several pages encountered security blocks. NCBO transformations establish artifact content, not independent licensing or production use. Node totals include vocabulary predicates and must not be represented as domain-concept counts.

Changes require merge and normal resource refresh/publication before live disappearance. No manual refresh or publication dispatched.
