# Causaly knowledge graph admission — issue #415

Status: Approved; upstream records verified; publication pending.

| Resource | Wikidata | Verified creation revision | Expected catalog URL |
|---|---|---|---|
| Causaly Bio Graph | [Q142375153](https://www.wikidata.org/wiki/Q142375153) | [2577472748](https://www.wikidata.org/w/index.php?title=Q142375153&oldid=2577472748) | `/resource/causaly-bio-graph/` |
| Causaly Pipeline Graph | [Q142375155](https://www.wikidata.org/wiki/Q142375155) | [2577472753](https://www.wikidata.org/w/index.php?title=Q142375155&oldid=2577472753) | `/resource/causaly-pipeline-graph/` |

## Identity and admission

The [provider's graph documentation](https://www.causaly.com/ai-platform/knowledge-graph)
explicitly identifies two named graphs with distinct scopes, connected through shared
targets and diseases. They are maintained data products, with dedicated product pages,
source provenance and described review/release processes. These records identify the
graphs, not the company, generic AI platform or an invented standalone ontology.

[Bio Graph](https://www.causaly.com/products/bio-graph) represents biomedical relationships
and their supporting/refuting literature evidence. [Pipeline Graph](https://www.causaly.com/products/pipeline-graph)
represents drug programs, targets, indications, modalities, developers and development stages.
The provider describes review of data releases for both resources.

Wikidata notability criterion 2: clearly identifiable entities described in substantive
public technical/product documentation (scope, data model, provenance, maintenance).
The basis is those documented entities, not OKG's desire to list them or performance claims.
Name/alias searches (Causaly, Bio Graph, Pipeline Graph and qualified names), exact official
URL checks across P856/P1324/P7510, and both live OKG datasets found no matching identity.
Name checks were repeated immediately before creation on 2026-12-03.

Both use route 1: direct P31 knowledge graph Q33002955, already mapped to KnowledgeGraph
in sources.ttl. No SourceInclusion, exclusion change or class expansion is required.

Each item has a sourced P31, its own P856 product URL and P973 graph documentation,
plus an English label, description and short product-name alias. Claims and references
were read back and verified after a dry run and creation. No existing items were changed.
No company item was found, so no speculative creator/developer/parent link was added.

Access is commercial through Causaly. The [published service terms](https://get.causaly.com/hubfs/Legal/Causaly%20Terms%20of%20Service%20v.2025.06.18.pdf)
distinguish hosted service and graph content; they do not establish an open graph license.
License, release/version, public download and source repository claims are omitted.

## Classification and publication

Accepted domain: Life Sciences for both. No unsupported tools, activities or standards tags.
The PR includes maintained classification reviews, their evidence and references to the existing vocabulary context;
generated catalog staging is excluded. Both reviews imported successfully. All 28 classification review/store tests passed
(4,915 subtests). Both product URLs returned HTTP 200 and passed production
content eligibility checks.

No Actions dispatched. Keep #415 open until the scheduled refresh/publication includes
both QIDs exactly once, with KnowledgeGraph type, Life Sciences domain, correct product
links, search results and functioning detail pages in one live generation. Only then mark
Included and close. Absence of an open license must remain accurately represented.
