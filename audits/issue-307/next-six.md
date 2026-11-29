# Issue 307: next six identity reviews

Two approved local decisions: exclude OWL_XML_Tool5 (Q138494262, FDSAJFAHSJK), and hold Test Dataset (Q138494495, PU). Implemented using SourceExclusion; Wikidata unchanged. Neither decision rests solely on the title.

Evidence: https://ncbo.github.io/kg-bioportal/graphs/resource/FDSAJFAHSJK/ and https://ncbo.github.io/kg-bioportal/graphs/resource/PU/ . The first artifact contains a minimal example.com families import model; the second has four undefined field labels. These are transformed KGX artifacts, not original OWL byte comparisons.

## Retained pending evidence

- testiiii1 (Q138494123, ASDF): metadata_http_error prevents inspection. Retrieval failure does not establish exclusion.
- test_cbi (Q138494481, TEST_CBI): actual botanical terms and references to Trait Ontology and Plant Ontology. Preserve pending identity/documentation review.
- DSIP_FieldLab_7 (Q138494496, DSIP7) and DSIP_Fieldlab_7 (Q138494629, DSIPFL7): substantive human-trafficking interview vocabulary. All 24 labeled DSIP7 terms and definitions match DSIPFL7; the latter adds Interviewee Gender and Interviewee ID. Namespaces and edges differ. Similarity does not establish interchangeable Wikidata identity.

## FieldLab repository history

https://github.com/surya-parthipan/DSIP_FieldLab_7 identifies the project as a FAIR-based ontology for nodes and graphs of perpetrators in human trafficking data. Its three commits are dated 2023-11-09, culminating in f20859794cbda0d4cc688ef89fd7af8061a21ef0 (Added Vocabs). Vocabulary files include IntervieweeGender and IntervieweeID. DSIPFL7 artifact IRIs point to this repository; DSIP7 uses fairdatacollective.com/template-vocabulary. This supports the DSIPFL7 source link but does not resolve the earlier deposit's version history or justify merging the items. No license inferred.

Sources: https://ncbo.github.io/kg-bioportal/graphs/resource/DSIP7/ ; https://ncbo.github.io/kg-bioportal/graphs/resource/DSIPFL7/ ; https://bioportal.bioontology.org/ontologies/DSIPFL7 ; https://github.com/surya-parthipan/DSIP_FieldLab_7/commits/main/ .

No manual refresh/publication requested. Local admission changes take effect after merge and normal refresh/publication.
