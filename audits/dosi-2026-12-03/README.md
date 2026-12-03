# DOSI admission review

Related request: https://github.com/SteveHedden/open-knowledge-graphs/issues/411

Status: **In review**. This is an evidence handoff, not an approved inclusion or
an executed Wikidata edit. No QID has been verified for this resource.

## Resource identity

| Field | Proposed value / evidence |
|---|---|
| Label | DOSI (also styled Dosi) |
| Resource | Semantic modeling and execution software, distinct from its maintaining company and the Apache Ossie specification |
| Official website | https://dosi.datus.ai/ |
| Maintainer | Datus, per the official homepage |
| Description | Apache Ossie-native semantic execution software that compiles compatible semantic models and metrics to database SQL and exposes CLI, MCP, REST/Arrow and Python interfaces |
| License | Elastic License 2.0, as linked by the official homepage; do not label DOSI open source based on the open Ossie specification |
| Suggested catalog scope | Semantic software; precise ingestible class or reviewed route requires maintainer assessment |

## Public evidence checked on December 3, 2026

- https://dosi.datus.ai/ — resource identity, maintainer, interfaces and license link.
- https://dosi.datus.ai/reference/ontology/ — business concepts, relationships and
  model mappings, with version-sensitive limitations. This does not establish
  that DOSI is an RDF database, ontology editor or knowledge graph construction tool.
- https://dosi.datus.ai/datus-extensions/ — documented metric semantics beyond the
  core interchange specification. Do not infer universal cross-runtime support.
- https://dosi.datus.ai/agents/plugin-demo/ — local coding-agent integration.

These first-party references support descriptive facts. They do not by themselves
settle Wikidata notability or OKG admission. Independent sources and the
appropriate admission route still need review.

## Identity and coverage checks

- A read-only Wikidata `wbsearchentities` name search for `DOSI` returned a family
  name, a video game and other unrelated entities. No matching semantic runtime
  was identified among the returned results. This bounded search is not proof
  that no Wikidata item exists.
- A `wbsearchentities` search for `dosi.datus.ai` returned no results. This is a
  text search, not an exhaustive P856/P1324/P7510 property lookup.
- A case-insensitive scan of this checkout's `data/software.json` and
  `data/ontologies.json` found no `dosi.datus.ai` URL or exact DOSI label/title.
  A direct request for live software JSON returned HTTP 403, so this is a
  repository-snapshot coverage check, not a live-generation certification.
- Do not reuse Q135014916 (the DOSI video game) or Q99908544 (the Dosi surname).

## Proposed next steps

Follow [the admission guide](../../docs/adding-resources-through-wikidata.md).

- [ ] Complete alias and exact website/repository property searches on Wikidata.
- [ ] Assess Wikidata notability and gather appropriate independent evidence.
- [ ] Determine a factual admission route. Do not classify DOSI as an RDF database
      or KG-construction tool merely to satisfy a source query.
- [ ] If an existing item is found, propose sourced corrections to that item;
      otherwise prepare an item-creation proposal for explicit review.
- [ ] Review and separately authorize any live Wikidata edits.
- [ ] Record the verified QID and accepted classification. A route-4 exception,
      if appropriate, needs a reviewed SourceInclusion rationale in sources.ttl.
- [ ] Verify the accepted item in a subsequent published OKG generation before
      marking the request Included.

This proposal changes no generated catalogs, source-admission configuration or
Wikidata records. It deliberately avoids placeholder QIDs and unsourced version,
release-date or standards-conformance claims.
