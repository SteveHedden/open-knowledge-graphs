# Specialist biological classifications — issue #395

Review date: 2026-12-02. This is an admission decision, not proof of live publication. No blanket expansion of Q7211 or biological-classification subclasses is proposed.

| Wikidata item | Decision | Identity and scope |
|---|---|---|
| Q782725 Baltimore classification | Approved; publication pending | Named virus classification framework. The original paper is documentation, not the resource itself. No claim that its modern seven groups all existed in 1971. |
| Q4832556 Structural Classification of Proteins | Approved; publication pending | Established protein structural/evolutionary classification database. SCOPe Q112202083 is a separately maintained extension; neither merge it nor import it implicitly. |
| Q5128407 Classification of mobile genetic elements / ACLAME | Approved; publication pending | Named classification database with protein families and higher-level groupings. Historical primary documentation establishes the resource; admission does not assert that its old service remains operational. Taxonomy here denotes a classification resource, not a claim that ACLAME is a formal organism taxonomy. |
| Q3845359 The Clements Checklist of Birds of the World | Approved; publication pending | Existing work/family item with P747 annual editions and separate 2007 hardcover edition Q135405064. Clarify its description and link Cornell's maintained checklist; retain historical dates, credits, identifiers and editions. Do not collapse Clements, eBird, and integrated eBird/Clements downloads or create another parent item. |
| Q2528057 ICTV taxonomy | In review | Existing OKG Q138362375 ICTV Virus Taxonomy overlaps this scheme; Q111974386 separately represents the database and Q580606 the organization. Do not introduce a second catalog entry or merge scheme/database solely because their URLs overlap. Resolve provenance of the BLOD-derived existing entry before reconciliation. Item histories show editors deliberately separated the scheme and database in August 2023, including removal of reciprocal same-as statements; do not undo that distinction without new evidence. |
| Q15920385 Taxonomy of diatoms | Rejected | Generic subject covering multiple competing classifications, not a single identifiable authored artifact. Its linked article discusses Round/Crawford/Mann, Adl and other schemes. Specific schemes would require their own evidence and identity checks. No Wikidata change. |
| Q25346440 Cladistic Classification of Class Sarcopterygii | Rejected | Insufficient evidence of a distinct maintained classification artifact. The linked English article is now a redirect to the biological group Sarcopterygii. Do not turn a compiled hierarchy or group into a new standalone resource. No Wikidata change. |

## Public evidence

- Baltimore's [original paper in Caltech's author repository](https://authors.library.caltech.edu/records/cc0m2-8bn34) identifies the proposed classification. Correct publisher DOI: [10.1128/br.35.3.235-241.1971](https://doi.org/10.1128/br.35.3.235-241.1971).
- [SCOP maintainer site](https://scop2.mrc-lmb.cam.ac.uk/) and [2020 database paper](https://doi.org/10.1093/nar/gkz1064) document protein classification. [SCOPe's maintainer](https://scop.berkeley.edu/) identifies the extension separately.
- [ACLAME's 2010 primary database paper](https://doi.org/10.1093/nar/gkp938) documents classification at multiple levels. Its article license is not imported as a database license.
- [Cornell's Clements site](https://www.birds.cornell.edu/clementschecklist/) connects the published book and ongoing checklist. [Download page](https://www.birds.cornell.edu/clementschecklist/download/) distinguishes the three downloadable products.
- [ICTV taxonomy browser](https://ictv.global/taxonomy) documents the classification and its release history. This does not by itself establish that all three Wikidata identities should merge.
- [Diatom article](https://en.wikipedia.org/wiki/Taxonomy_of_diatoms) and [Sarcopterygii redirect](https://en.wikipedia.org/wiki/Cladistic_classification_of_Sarcopterygii) were inspected for item identity, not used to invent new biological facts.

## Implementation and verification

Name/alias searches, URL searches and live catalog searches are recorded in the accompanying audit. No new Wikidata items are needed. Supported changes add documentation/access links, the ACLAME alias, and clearer SCOP/Clements English descriptions. All existing statements, references, qualifiers, labels and sitelinks are retained.

The four additions use individual `SourceInclusion` records. Their exact normalized descriptions support Life Sciences. Tools and activities were reviewed and left unassigned where the imported text does not support a term. No license, current version or current service availability is inferred.

Let the scheduled refresh publish. Before marking Included, verify each record's catalog identity, Taxonomy type, description, source links, Life Sciences classification, generated detail page and search visibility. Keep #395 open while publication or ICTV reconciliation remains unresolved. No Actions dispatch is authorized.
