# Admission review: issues #371–382

Reviewed on 2026-12-02. The 12 issues cover 13 distinct resources (two aerOS
ontologies). The per-resource `*-plan.json` files are the evidence-backed dry-run
claim plans. No plan alone asserts that a Wikidata item was created or a resource
was published. Receipts and subsequent issue comments record those transitions.

## Identity and notability

Name/alias searches and exact URL searches across P856, P1324 and P7510 found no
matching artifact items. The audit includes both HTTP/HTTPS URL variants and
namespace forms. Existing BOT research topic Q120970656, OSLC initiative Q7096190,
DBLP bibliography Q1224715, GConsent paper Q64225242, unrelated intelligence
ontology Q55118238 and OpenADR paper Q58741304 are preserved. Live catalog search
found the existing DBLP bibliography and unrelated AIRS ontology, but none of the
13 scoped artifacts. Search indexes can lag; these are dated checks, not a claim
that absence can be proven permanently.

Each candidate satisfies Wikidata notability criterion 2 on the strength of its
identifiable original schema/ontology and substantive publisher documentation.
An independent article is not mandatory under the public admission guidance.
The current live sources were fetched successfully; `source-checks.json` records
URLs, response status and content hashes. Immutable artifact URLs are preferred.

## Schema admission

Q1397073 is data schema, not XML schema. Direct P31 membership maps to the
existing OKG Schema type; subclass traversal is disabled. The direct cohort
contains eight existing items, recorded in `schema-cohort.json`. This includes
vector-tile schemas, OpenDXL, HED, and records with incomplete or mixed metadata.
The change admits class membership to acquisition, not automatic detail-page
publication: existing identity, metadata, exclusion and page-quality checks remain.
No candidate-specific import exception or false XML/ontology classification is
introduced. The importer and audit-query regression verifies direct inclusion,
exclusion of indirect descendants and preservation of existing ontology behavior.

## Metadata scope and classifications

BOT uses artifact-declared CC BY 1.0. OSLC uses the current machine-readable
artifact's Apache 2.0 grant, not the older archive or specification prose license.
DBLP's schema revision is 2026-09-07. GConsent retains its recovered author homepage.
AIRS release status is unresolved; no final-version claim is proposed. The aerOS
repositories require authentication and are not presented as public access links.
Infores schema CC0/version 1.0.0 is distinct from package Apache 2.0/version 1.2.2.
COSMoS has no unambiguous schema-specific license grant, so P275 is omitted; the
content-package release and identifier suffix are not asserted as schema versions.

The initial plans' domain proposals were refined against actual normalized Wikidata
evidence after creation. All 13 classification results were validated and imported
through `classification_review.py`: 12 domain assignments, nine supported
OWL/LinkML/RDF/DCAT use relationships, and one provenance/lineage activity.
Infores has supported LinkML/provenance assignments but no forced subject domain
from its generic normalized description. OSLC is General / Cross-domain, following
its publisher's explicit scope (see the description-review and receipt).
The AIRS intelligence-ontology and AIRR Commons Ontology Library name collisions
were rejected as usage evidence. DBLP's schema title was not treated as proof of
using the separate RDF Schema vocabulary. Unsupported activity dimensions remain
empty; all applicable dimensions were considered.

Classification inputs were staged from actual Wikidata entity revisions through
OKG's ResourceRecord, slug assignment, RDF and JSON projection functions, then
reviewed using the normal immutable-evidence/import workflow. Generated staging
datasets are not committed for publication. Only the 13 review records and their
exact evidence/context dependencies accompany the audit. The scheduled importer
will regenerate resource metadata; the publisher revalidates and applies compatible
reviews. A changed description or conflicting slug will correctly require review.

## Publication boundary

All 13 items and their 80 referenced claims, including planned version-date
qualifiers, were read back and verified. Receipts retain QIDs and revision IDs.
No Actions dispatch is authorized for this work. The scheduled refresh publishes
Wikidata metadata and the normal publisher applies compatible committed reviews.
Accepted resources remain Approved and issues stay open until live dataset,
search, detail page, links, license scope, classification and duplicate checks
succeed. Creation/edit receipts alone are not evidence of inclusion.

The current main branch schedules the combined refresh at 00:00 Costa Rica time
(06:00 UTC), followed by publication after that batch completes.
