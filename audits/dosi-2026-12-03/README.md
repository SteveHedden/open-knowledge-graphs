# DOSI admission and implementation

Related request: https://github.com/SteveHedden/open-knowledge-graphs/issues/411

Status: **Approved — Wikidata implementation verified; publication pending.**

Joanna He's original research in PR #412 established the product identity,
licensing distinction and ontology-support limitations. The subsequent admission
review identified an existing class-based route; no individual inclusion or new
import rule is required.

## Identity and admission

DOSI is Datus's semantic execution engine, with an in-process Python library,
CLI and server interfaces. It is distinct from Datus and Apache Ossie.

- Wikidata: [Q142368269](https://www.wikidata.org/wiki/Q142368269).
- Verified creation revision: [2577311477](https://www.wikidata.org/w/index.php?title=Q142368269&oldid=2577311477).
- Official website: https://dosi.datus.ai/
- Direct `P31 = software library (Q188860)` and `P2283 = Apache Ossie (Q141916381)`.
- Route 3 applies: Apache Ossie already occurs as a Standard in the live resource
  snapshot. The direct-library rule in `sources.ttl` requires this relationship.
- Notability assessment: a clearly identifiable released software artifact,
  describable using substantive public technical documentation and package
  records. Independent press coverage is not a universal prerequisite. Wikidata's
  community retains authority over disputed cases.

Before creation, searches covered DOSI, Dosi engine, dosi-engine, Datus, Datus OSI
engine, datus_osi_engine and osi-engine. Exact URL searches across
P856/P1324/P7510/P973 covered homepage variants, PyPI and distribution repository
URLs. No matching item was found. The game Q135014916 and surname Q99908544 are
unrelated. Live software and resource datasets contained no DOSI record.

## Sources and verified claims

- [Python API](https://dosi.datus.ai/python/): the `dosi-engine` wheel embeds the
  engine in the Python process as `dosi_engine.Engine`; supports the library class
  and use of Apache Ossie.
- [PyPI 0.2.2](https://pypi.org/project/dosi-engine/0.2.2/): artifact identity,
  version 0.2.2, release date November 18, 2026, and Elastic-2.0 licensing.
- [Distribution repository](https://github.com/Datus-ai/dosi-dist) and
  [LICENSE](https://github.com/Datus-ai/dosi-dist/blob/main/LICENSE): compiled
  binaries; no published source. Do not use this as `P1324`.
- [Ontology documentation](https://dosi.datus.ai/reference/ontology/): business
  concepts, relationships and model mappings compiled into SQL. Does not establish
  RDF database storage or a knowledge-graph-construction purpose.
- [Extensions](https://dosi.datus.ai/datus-extensions/): vendor extensions and
  specification versions must not be confused with the engine release.

Seven sourced statements were created and read back: P31, P2283, P856, two P973
links, P275 Elastic License (Q104835286, SPDX identifier Elastic-2.0), and P348
0.2.2 with a P577 release-date qualifier. The license concerns DOSI, not the
separate Apache Ossie standard. No source-code repository, developer organization
QID or unsupported graph-software class was invented.

## OKG classification and publication

The accepted classification review assigns Technology & Web and Developer Library.
The latter reflects the reusable engine API and its documented semantic model and
ontology relationship constructs. No graph database, RDF mapping, SPARQL or KG
construction type is assigned. The upstream `uses` relationship supplies the
Apache Ossie connection without an item-specific admission exception.

Classification review/evidence/context files are maintained inputs. Catalog
JSON/Turtle and generated pages are not part of this change.

The live snapshots observed during review were software `2026-12-02T11:39:50Z`
and resources `2026-12-02T12:05:00Z`. They precede this creation. No Actions were
manually dispatched or approved. Publication is left to the scheduled refresh.

After refresh, verify Q142368269 in the live dataset, search and detail page;
check homepage/documentation, license and release scope, classifications, uses
relationship and duplicate identity. Keep #411 open until those checks pass;
Wikidata creation and this PR's merge do not constitute live inclusion.
