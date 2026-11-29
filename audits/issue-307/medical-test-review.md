# Issue 307: medical vocabularies and test deposits

User approved two inclusions with improved descriptions and four local exclusions. Exclusion is binary in the live catalog; reconsideration conditions are recorded reasons, not a third catalog state. No Wikidata deletions or classification changes.

## Retained

- COHSI2TERMSWEEKX Q138494538: published artifact identifies Week X reporting in the CoHSI2 study at Leiden University Medical Center; contains clinical laboratory and study-reporting terms. Description revision 2575944821.
- KENYAANC Q138494555: artifact identifies controlled terms and semantic properties for the VODANA Kenya ANC template, including antenatal, delivery and newborn-care terms. Description revision 2575944825.

Both descriptions read back verified; all prior claims preserved. No licenses inferred.

## Excluded locally

- Q138494613 (ROCKNROLLTEST): Local exclusion: the artifact explicitly describes itself as an incomplete, partly invented geology vocabulary for a pre-M4M workshop test.
- Q138494685 (TP4): Local exclusion pending adequate evidence: family-relations deposit with example.com namespace, BioPortal RDF error and NCBO no_download_file status; no usable artifact verified. Reconsider if a usable artifact and identity documentation are provided.
- Q138494729 (FLDLB3): Local exclusion: minimal hospital, patient and doctor demonstration whose linked publisher repository describes itself as test.
- Q138494749 (TST7): Local exclusion pending adequate evidence: basic patient-form vocabulary uses CEDAR editor URLs as term identifiers; independent reusable-resource identity is insufficiently documented. Reconsider when documentation establishes its scope and identity.

## Evidence and limitations

Downloaded NCBO KGX transformations and inspected nodes/edges. These are not original OWL byte comparisons. COHSI2TERMSWEEKX: 78 nodes/95 edges; KENYAANC: 152/224; ROCKNROLLTEST: 11/1; FLDLB3: 21/30; TST7: 23/24. Totals include metadata nodes and must not be called domain-class counts. TP4 has no transformed artifact; original BioPortal summary reports family relations, example.com URI and RDF error. Artifact absence alone was not treated as proof of fictitious identity.

FLDLB3's artifact points to https://github.com/Rens-byte/Fieldlab3-2 ; repository README says test. TST7 contains a patient form with patient ID, name, date of birth, diagnosis, ethnicity and gender; identity remains insufficiently documented. No claim that the two FieldLab records are identical.

Sources:
- https://ncbo.github.io/kg-bioportal/graphs/resource/COHSI2TERMSWEEKX/
- https://ncbo.github.io/kg-bioportal/graphs/resource/KENYAANC/
- https://ncbo.github.io/kg-bioportal/graphs/resource/ROCKNROLLTEST/
- https://ncbo.github.io/kg-bioportal/graphs/resource/TP4/
- https://ncbo.github.io/kg-bioportal/graphs/resource/FLDLB3/
- https://ncbo.github.io/kg-bioportal/graphs/resource/TST7/
- https://bioportal.bioontology.org/ontologies/TP4
- https://github.com/Rens-byte/Fieldlab3-2

No manual refresh/publication dispatched. Local exclusions require merge and normal refresh/publication.
