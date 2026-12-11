# Adding Resources Through Wikidata

Open Knowledge Graphs (OKG) does not maintain its own resource records. Everything in the
catalog is pulled from Wikidata by `scripts/fetch_data.py` on a daily refresh. This means the
usual way to correct resource metadata is to **edit the corresponding Wikidata item**,
then let (or trigger) a refresh pick it up. Discovery rules, reviewed inclusions and
exclusions are configured in `sources.ttl`; changing those can also affect which
Wikidata items appear in OKG.

This guide covers how to do that responsibly, whether you're a human contributor or an agent
working on a batch of candidates. It applies to both humans and AI agents; agents should follow
it exactly, not improvise around it.

## Inclusion: four alternative routes

A resource can qualify through **any ONE of the following four routes**. These
are alternatives, not four requirements to satisfy together. In particular,
failing route 1 does not rule out routes 2–4. The exact mappings and reviewed
inclusions are maintained in [`sources.ttl`](../sources.ttl).

1. **Supported Wikidata class membership.** The item is an instance of a
   supported ontology, vocabulary, taxonomy, knowledge graph, ontology language,
   standard/schema, or software class. See the [class tables and traversal
   rules](#3-okg-ingestible-classes): some routes include subclasses, while others
   require direct `P31` membership.
2. **Software with an explicit knowledge graph construction purpose.** The
   item's `P31/P279*` resolves to software (`Q7397`) **and** its `P366` (use)
   includes knowledge graph construction (`Q120971305`). Both conditions are
   required within this route. See [purpose-based software
   inclusion](#software-with-an-explicit-knowledge-graph-construction-purpose).
3. **A software library using a qualifying semantic resource.** The item is a
   direct instance of software library (`P31 = Q188860`) and has a `P2283` (uses)
   link to an existing OKG resource typed Ontology, OntologyLanguage, Schema, or
   Standard in the pinned resource snapshot. A link only to a KnowledgeGraph
   does not qualify. See [the library route](#libraries-that-use-semantic-resources).
4. **An individually reviewed inclusion.** A specific Wikidata item is admitted
   through an evidence-backed `SourceInclusion` in `sources.ttl`, with a public
   rationale. This covers reviewed gaps in the normal discovery routes; it is
   not a blanket admission of similar products. A proposed exception is not
   yet an accepted inclusion. See [reviewed inclusions](#reviewed-software-inclusions).

**Shared checks still apply to every route:** resolve identity and duplicates,
check that the item represents the resource rather than its maintaining
organization, assess standalone components/forks, and support Wikidata claims
with appropriate public evidence. New Wikidata items must meet Wikidata's own
notability criteria. Never alter facts merely to make an item match an import
query. Recorded exclusions and unresolved admission holds still apply.

An open-source license or a Turtle download is **not a universal admission
requirement**. Record licensing, access and release status accurately; do not
infer them from class membership. Catalog eligibility is also separate from
[detail-page publication checks](#detail-pages-without-a-homepage).

## Thematic batches and statuses

Research and implementation work should be organized into coherent thematic batches, with one
GitHub issue per batch. A batch might cover agent memory and context graphs, KG construction,
SHACL validation, ontology engineering, or SPARQL tooling. Aim for roughly 8–15 candidates when
that fits the topic, but favor a coherent scope over an arbitrary count.

Every candidate has one of five statuses:

| Status | Meaning |
|---|---|
| **Candidate** | A potentially useful resource that has not yet been researched. |
| **In review** | Its identity, relevance, OKG coverage, and Wikidata status are being checked. |
| **Approved** | It is a suitable standalone OKG resource; Wikidata/ingestion work remains. |
| **Included** | It has been verified in the published OKG catalog. |
| **Rejected** | It will not be added; the issue must state the short reason. |

Before opening a batch issue, do enough preliminary research to identify obvious duplicates,
organizations, components, forks, existing OKG records, and likely Wikidata matches. It is fine
for an issue to contain a mixture of statuses. The issue is an implementation handoff: another
contributor or agent should be able to pick it up, complete any remaining research, make the
approved Wikidata changes, refresh OKG, and verify the results without repeating the initial
discovery work.

Mark a resource **Included** only after verifying it in OKG, not merely after editing Wikidata.
Use **Rejected** for duplicates, non-resource organizations, non-standalone components, resources
outside OKG's scope, and candidates lacking sufficient evidence. Put the reason in the issue's
Notes column rather than inventing additional statuses.

## 1. Resolve identity before doing anything else

Before creating a new Wikidata item or touching an existing one, confirm what you're looking at:

1. **Search Wikidata by name and known aliases first.** Use the Wikidata search UI or
   `wbsearchentities` for the resource's name, acronym, and any alternate names/former names.
   Standards and vocabularies are especially prone to duplicate items under different acronyms
   (e.g. "HS" vs. "Harmonized System").
2. **Search by URL.** If the resource has an official website, namespace URI, or source
   repository, search Wikidata for items carrying that URL in `P856` (official website),
   `P1324` (source code repository), or `P7510` (URI).
3. **Search the OKG catalog itself** (`data/ontologies.json` / `data/software.json`, or the live
   site's search) to confirm it isn't already present under a different QID or label.
4. **If a candidate item already exists**, do not create a duplicate. Work out whether the gap
   is (a) missing/incomplete claims on the existing item, or (b) a classification problem (see
   §3) that's keeping `fetch_data.py` from picking it up.
5. **If no item exists**, only then proceed to create one (§5).

Getting this step wrong is the single most common failure mode: duplicate items fragment
Wikidata and eventually fragment the OKG catalog too.

## 2. Resources vs. organizations, components, and forks

Wikidata items frequently exist for the *organization* or *ecosystem* around a resource without
one existing for the resource itself, or vice versa. Keep these distinct:

- **The resource** — the ontology, vocabulary, taxonomy, knowledge graph, or software artifact
  itself. This is what OKG catalogs.
- **The maintaining organization** — e.g. the standards body, foundation, or company. This is
  *not* itself an ontology/vocabulary/software item, even if the org's Wikidata item is the one
  that best matches your search. Example from issue #20: **UN/CEFACT** and **GLEIF** each have
  Wikidata items, but those items are classed as organizations — the standards body, not the
  vocabulary it publishes. Don't reclassify an organization's item as a resource; find or create
  the item for the resource itself.
- **A component or sub-module** — e.g. a single vocabulary module that's part of a larger
  ontology suite. Use `P361` (part of) to relate it to the parent rather than treating it as a
  standalone catalog entry, unless it's independently notable and separately maintained.
- **A fork or derivative** — forks of an existing tool/ontology are usually not separate catalog
  entries unless they've diverged into an independently notable project (different maintainers,
  different scope, its own adoption). When in doubt, note the fork relationship (`P361`, or a
  description mentioning the upstream project) rather than adding it as an unrelated entry.

When you're not sure whether something is a distinct resource, organization, component, or fork,
say so explicitly in your research notes and default to the more conservative choice (i.e., don't
create a new item).

## 3. OKG-ingestible classes

For route 1, `scripts/fetch_data.py` discovers items whose `wdt:P31/wdt:P279*`
(instance of / subclass of) resolves to one of these Wikidata classes. The other
three inclusion routes remain available when this class-based route does not apply:

| Wikidata QID | OKG class |
|---|---|
| Q324254 | Ontology |
| Q1469824 | ControlledVocabulary |
| Q8269924 | Taxonomy |
| Q33002955 | KnowledgeGraph |
| Q7095059 | OntologyLanguage |
| Q7247749 | ControlledVocabulary (product classification) |
| Q2976602 | Taxonomy (industry classification scheme) |

Data standards and schemas use **direct `P31` membership only**, with
`okg:includeSubclasses false` in `sources.ttl`. Subclasses require separate review;
this class expansion does not automatically admit other items. Separately reviewed
`SourceInclusion` decisions remain available under route 4.

| Wikidata QID | Class | OKG type |
|---|---|---|
| Q45941145 | Data standard | Standard |
| Q1924747 | Metadata standard | Standard |
| Q18616720 | Bibliographic data format | Standard |
| Q61782522 | Data interoperability standard | Standard |
| Q61782519 | Health data interoperability standard | Standard |
| Q9341450 | Semantic standard | Standard |
| Q1043076 | XML schema | Schema |
| Q1397073 | Data schema | Schema |
| Q41623316 | Metadata scheme | Schema |
| Q116671597 | Bibliographic standard | Standard |

The data-schema route admits direct instances of reusable schemas, including
LinkML schemas, without requiring XML or ontology typing. Keep the source schema
distinct from generated serializations, software packages, populated registries,
and data instances. Direct metadata-scheme membership is also supported, without
expanding all data-schema subclasses. Named application profiles can qualify when
they are independently documented and maintained; a namespace alone does not make
an internal schema module a standalone resource. Recorded component exclusions and
unresolved artifact-identity holds apply even when class membership is correct
(see [the metadata-scheme review](https://github.com/SteveHedden/open-knowledge-graphs/issues/407)).
Schema-specific licenses and versions take precedence over
unrelated package metadata; omit claims whose scope is unresolved. This does not
admit subclasses automatically or relax metadata and detail-page checks.

These appear in **Ontologies, Vocabularies & Standards**, using the existing resource
URLs and dataset identifiers. Existing page-quality gates still apply. A missing
page is a metadata-review task, not evidence that a class member is irrelevant.

Software resources are pulled separately, matched against:

| Wikidata QID | Meaning |
|---|---|
| Q124653107 | semantic web software |
| Q140639670 | AI agent memory software |
| Q595971 | graph database |
| Q137916409 | graph database management system |
| Q108810446 | graph visualization software — direct instances only |
| Q453843 | ontology editor — direct instances only |

Graph visualization software and ontology editors use direct `P31` membership
(`okg:includeSubclasses false`). Their subclasses require separate review. Ontology
editors can use non-RDF models; inclusion does not imply RDF/OWL/SPARQL support.
New imports go through metadata hygiene review; class membership does not establish
open-source licensing, current availability, or maintenance status. Existing records
that also match another software class are deduplicated by Wikidata QID.

### Software with an explicit knowledge graph construction purpose

An additional general route admits items whose `P31/P279*` resolves to software
(`Q7397`) **and** whose exact truthy `P366` (use) value is knowledge graph
construction (`Q120971305`). Both conditions are required. Libraries, packages and
software suites may qualify through their software ancestry; their class alone
is insufficient. No new Wikidata class or item-specific exception is required.

Generic information retrieval, retrieval-augmented generation, `P2283` (uses) a
knowledge graph, an embedding similarity graph, or a product name containing
“GraphRAG” does not establish this purpose. Organizations, methods and concepts
without a software instance classification are excluded from this route. Source
any Wikidata purpose claim from substantive documentation of the capability;
never add it merely to satisfy the query. Existing metadata, classification and
page-quality checks still apply, and overlapping routes deduplicate by QID.

Microsoft GraphRAG qualifies through its documented knowledge graph construction
pipeline. Repo Mind Light uses the existing AI agent memory software route.
GraphRAG Zero's documented retrieval component does not currently establish KG
construction or independent agent-memory functionality; it remains outside OKG's
current admission routes, while retaining its valid Wikidata identity and the
Repo Mind Light uses relationship. See issue #293 for the evidence and decisions.

A resource may be absent because its Wikidata statements do not satisfy any
configured discovery route. Check all four routes before recommending rejection
or a classification change. Industry classification schemes (`Q2976602`) and
product classifications (`Q7247749`) are now supported directly by the mappings
above. An organization's item still must not be reclassified as its resource:
for example, distinguish GLEIF from the RDF ontology modules it publishes.

When a classification edit touches an existing, community-maintained item rather than one you
created, treat it with more caution than creating a net-new item (see §6). Only add a `P31`
claim when the new class is clearly defensible and sourceable — not just convenient for OKG's
ingestion query.

## 4. Wikidata notability and sourcing

Before creating any new item, assess it against
[Wikidata's notability policy](https://www.wikidata.org/wiki/Wikidata:Notability).
An item must meet at least one of the policy's criteria: a qualifying Wikimedia sitelink,
a clearly identifiable conceptual or material entity describable using serious public
references, or a structural need within Wikidata. Record which criterion applies and the
supporting evidence. OKG's desire to catalog a resource does not itself establish a structural
need within Wikidata.

- **Independent coverage is helpful, but not required by OKG.** A project's official
  documentation, specification, public source repository, license, and release records can
  support the identifiable-entity criterion. Evaluate their substance, credibility, and
  consistency; the existence of a repository or promotional landing page alone does not
  automatically establish eligibility. A Wikipedia article, external review, or third-party
  adoption is not a mandatory prerequisite.
- Verify that the sources describe a distinct resource and support the proposed claims.
  Prefer direct references for website, repository, license, creator/developer, and release
  metadata. Separate verified facts from marketing claims and unresolved questions.
- If the available evidence does not establish any applicable Wikidata criterion, document
  the specific gap and defer creation. Do not reject a resource solely because independent
  sources are absent. Wikidata's community ultimately decides disputed cases.

## 5. Creating new items and recommended properties

When identity resolution (§1) confirms no item exists and notability (§4) is satisfied, create
the item and populate it with the properties `fetch_data.py` actually reads. Missing a property
just means that field is blank in the catalog, but these are the ones worth setting:

**For an ontology / vocabulary / taxonomy / knowledge graph:**
- `P31` — instance of (one of the classes in §3, or a subclass of one)
- `P856` — official website
- `P1324` — source code repository (if applicable)
- `P7510` — URI (namespace URI, for RDF/OWL vocabularies)
- `P275` — license
- `P361` — part of (parent ontology/organization, if applicable)
- `P170` / `P50` — creator / author
- `P348` — version identifier, when the resource has explicit versioned releases; pair
  its supported release date with a `P577` qualifier on that same statement

**For software:**
- `P31` — instance of (Q124653107 semantic web software, Q140639670 AI agent memory
  software, Q595971 graph database, or Q137916409 graph database management system,
  as appropriate)
- `P856` — official website
- `P1324` — source code repository
- `P275` — license
- `P361` — part of (if it's part of a larger project/org)
- `P178` / `P170` / `P50` — developer / creator / author
- `P348` — software version, with its supported release date as a `P577` qualifier
  on that same statement

For release dates, preserve known year/month/day precision and cite supporting
references. An item's standalone publication/inception date is not a version's
release date. An undated version can appear as metadata, but cannot create a dated
release event. OKG does not currently poll repository releases: a GitHub release
missing from Wikidata will remain unknown to this integration. See
[release and event semantics](releases-and-events.md).

A note on `creator`/`author`/`developer`: OKG preserves human credits and also audits apparent
organization-valued `P170`, `P50`, and `P178` relationships for its reviewed organization registry.
Use the Wikidata property that describes the real relationship; do not substitute `creator` merely
to make an organization appear. The registry validates that the value is actually an organization
and keeps the resource-specific role and source property, so ambiguous or mistyped values may be
marked unresolved or rejected rather than published as organizations.

Follow the existing script pattern for bot-driven creation (see §6) rather than hand-editing
items one field at a time in the Wikidata UI, especially for batches.

## 6. Cautious editing — human and agent, bot policy

- **Prefer scripted, reviewable edits over ad-hoc UI clicks**, especially for batches. The
  established pattern in this repo is a one-off `scripts/create_<resource>_item.py` script per
  new item: it logs in as the project's Wikidata bot account, creates the item, and adds claims
  one at a time (`P31` first, then license/language/repo/website/version as known). Support a
  `--dry-run` mode so the script's intended writes can be reviewed before they hit Wikidata.
- **Never bulk-create or bulk-edit without a dry run first.** Wikidata edits are public,
  attributed, and scrutinized by the broader editor community — a bad batch is a reputational
  problem, not just a data problem.
- **Editing existing, community-maintained items (Track B–style P31 additions) deserves more
  scrutiny than creating net-new items (Track A–style).** Wikidata items have no single owner,
  but other editors may be actively maintaining or watching one. Only add claims that are
  independently defensible, cite sources where you can, and avoid removing or overwriting
  existing classifications — add to them.
- **Bot accounts should follow Wikidata's bot policy**: run under an approved bot flag/account
  where required, avoid high-volume edits without a Wikidata bot approval for sustained/large
  batches, identify the bot's owner/contact in its edit summary or user agent, and pause if
  reverted rather than re-applying the same edit.
- **Agents should not merge their own Wikidata edits into a PR-worthy "done" state without a
  human reviewing the diff of claims added**, particularly for Track B–style edits to
  externally-maintained items.

## 7. Post-refresh verification

After new items are created or existing items are reclassified, they won't appear in OKG until
the next catalog refresh:

1. Run `python scripts/fetch_data.py` (or wait for the daily `update-data.yml` GitHub Action).
2. Confirm the resource now appears in `data/ontologies.json` / `data/software.json` (or the
   corresponding `.ttl` file) with the QID you created/edited.
3. Spot-check that the fields you expect (website, license, category, software type) are
   populated, not just that the record exists.
4. Confirm categorization: new items go through `scripts/classify_categories.py` (backfill) or
   the incremental classification step inside `fetch_data.py` — check `data/categories.json` for
   a sane category rather than leaving it unclassified.
5. If a resource you expected to see is still missing after a refresh, re-check §3 first — it's
   almost always a `P31` classification issue, not a bug in `fetch_data.py`.
6. Note the outcome (created, reclassified, excluded for notability, deferred) in the tracking
   issue so the batch has a clear paper trail — see the resource-batch issue template for the
   expected structure.

## Scope note

This workflow and its issue template cover **Wikidata research, modeling, and catalog
ingestion only**. Social-media promotion of newly added resources is a separate, non-GitHub
workflow and should not be folded into these issues or this guide.


### Documentation and downloads on detail pages

OKG imports all Wikidata **described at URL (P973)** and **full work available at URL (P953)** values into the `documentation` and `downloads` arrays in catalog JSON, with corresponding RDF links. Individual resource and software pages show these under **Documentation** and **Downloads / full text**. The resource table retains its existing links; these fields add no table columns or row links.

These links supplement the official homepage (P856) and source repository (P1324). Prefer a GitHub repository root for the user-facing repository link. Preserve documentation, publication and direct artifact links in their own roles. A P953 link may lead to full text or an archive, so OKG does not infer a file format, license or working download from the property alone.

Records must still meet the existing detail-page eligibility criteria. Adding documentation or download links does not create a page for an otherwise ineligible record. OKG continues to import English descriptions only.

### Additional metadata on individual pages

The resource and software imports retain non-deprecated P275 license statements
with their qualifiers, P155/P156 predecessor/successor relationships, P6216
copyright status, P7510 namespace statements, additional P856 official websites
and P1324 source repositories, and properties whose Wikidata type
is ExternalId. These appear as `detailStatements` in catalog JSON, backed by
`okg:detailStatement` RDF statements and `okg:statementMetadata` source metadata.
English labels are used when available; otherwise the source value/identifier is
shown. Each displayed statement links to its Wikidata statement.

Individual HTML pages show all licenses and keep each qualifier attached to its
own statement. Normal-rank statements are retained alongside preferred statements
because they may describe different versions or components. Deprecated statements
are omitted. Date qualifiers retain precision/calendar; unsupported date forms
are identified rather than converted to an invented date. Scoped licenses are
not flattened into an unqualified Schema.org license assertion.

Documentation (P973) and download/full-text (P953) URLs continue to appear on
existing individual pages. These supplementary fields do not add table columns,
change the table's three core links, or relax page-admission requirements.

## Reviewed software inclusions

Software normally enters through routes 1–3 above. For an explicitly reviewed
scope gap, route 4 uses a `SourceInclusion` identifying one Wikidata item and its
catalog dataset, with a public rationale and evidence. Reviewed resource examples
also include RO-Crate and RDF; this mechanism is not limited to software. GraphScope
(issue #233) uses this route because its umbrella graph computing platform is not
a graph database and the supported classes do not accurately describe it.

This is an item-specific exception, not permission to import all instances of
software or to alter Wikidata classifications for catalog eligibility. Metadata
still comes from Wikidata through the normal batching, completeness checks,
release enrichment and page-generation pipeline. Inclusions are deduplicated
against class-discovered items. Remove an exception when an appropriate supported
class covers the item; additions require their own review.

### Detail pages without a homepage

A meaningful label and description plus a verified access page are sufficient
for a detail page. When Wikidata has no homepage, publication checks the source
repository, or the first valid documentation URL if no repository is recorded.
The same content, availability and recheck rules apply. A download alone does
not satisfy this HTML-page check. Existing homepage values retain precedence.

This selection does not create a homepage claim or relabel a repository as a
Homepage button. Source and documentation links retain their original roles.
New or changed access URLs require verification before a page is admitted;
previously published membership is bound to the exact selected access URL.

### Unavailable homepage links

Keep accurate homepage history in Wikidata. OKG records checked URL availability
separately in `data/page_qids.json` under `homepageHealth`. The catalog hides
Website links marked `unavailable`, without removing the resource, its Wikidata
link, repository link, or imported homepage value. Detail-page rendering also
omits an unavailable homepage button. A successful content check restores it.

HTTP 403, exhausted 429, and explicit AWS WAF 202 challenges are access
restrictions, not proof of a broken website. TLS/client protocol failures alone
do not suppress a link. Other exhausted connection failures, HTTP errors, and
error/parked pages are marked unavailable. These are availability observations,
not claims that the resource has been discontinued.

When a URL already marked `unavailable` answers with one of those challenges, the
finding stays `unavailable` (the link stays hidden) and becomes `blocked: true`
with reason "blocked by bot challenge" and today's `checkedAt`. The earlier
observation, such as an HTTP 404, is kept as `lastObserved`, so it is not shown as
the current result. A later successful check replaces the finding.

When there is no homepage and no repository, every documentation link is tried in
recorded order, and the first working one is used. Malformed URLs are skipped.
A link whose latest check was inconclusive because of a TLS/client protocol
error does not outrank a fallback that passed verification, even if an earlier
check marked that link available. The last availability observation is preserved;
`verificationError` and `lastAttempted` record the inconclusive attempt and trigger
a recheck. A later successful check clears those fields. A recorded repository
still takes precedence over documentation links.

A successful response does not show that a URL is still the resource's website.
A reviewed finding with the reason `unrelated content` (for example, a lapsed
domain that now redirects to an unrelated commercial site) is added to
`validation/homepage-health.json`. It is never requested or cleared by a
successful response, and the link is hidden like a dead one, including when it is
an additional official website (P856) statement rather than the selected
homepage. Remove the entry once Wikidata no longer lists the URL.

`validation/homepage-health.json` seeds reviewed exact-URL findings (for example,
a publisher backend error concealed by a bot challenge). Existing observations
are retained across publication baselines; unavailable candidates are retried.
A verified working replacement URL is unaffected by the old URL's status.
Skipped link checks do not manufacture new results. No Wikidata statements are
changed by this display policy.

Homepage checks expire after seven days, including checks for retained detail pages. Missing or invalid check dates trigger a recheck; unavailable URLs are retried on each publication. Rechecking never removes an established detail page solely because its homepage fails; the Website link is hidden independently. The first run after introducing dated checks will also check legacy undated entries.


### Libraries that use semantic resources

Software discovery also admits direct Wikidata instances of software library
(`P31 = Q188860`) with an explicit `uses` (`P2283`) link to an existing OKG
resource typed Ontology, OntologyLanguage, Schema, or Standard. This is a
general source-class rule in `sources.ttl`, not a project-specific inclusion.
It does not traverse subclasses of software library. A link only to a
KnowledgeGraph does not qualify through this route. Existing admission routes
remain available.

Targets come from the pinned resource snapshot restored before the software
refresh. The importer logs its SHA-256 and each qualifying relationship. A
missing or malformed snapshot fails the refresh; an empty eligible target set
admits no libraries through this route. A newly added resource may need to
appear in the next pinned snapshot before its library can qualify.

`uses` does not assert implementation or standards conformance. Normal metadata,
license, and release handling still applies, and missing Wikidata statements can
leave valid libraries undiscovered.

### Licenses attached to version statements

When a license applies to a specific version, P275 may be a qualifier on its
P348 statement. Imports preserve these statements and their qualifier labels in
`detailStatements`. The detail-page facts panel displays that license only when
the statement identity and version match the selected `latestRelease`, and the
selection is unambiguous. It explicitly includes the version scope (for example,
`MIT License (version: 1.0.1)`). Historical version licenses remain in Sources and
details. A selected version license takes precedence over flattened license text
for that summary, but is never emitted as a resource-wide Schema.org license.
The catalog table's existing flattened license field remains unchanged.
