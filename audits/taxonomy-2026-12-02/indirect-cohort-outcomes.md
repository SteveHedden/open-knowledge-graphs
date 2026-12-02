# Indirect taxonomy cohort: 59 candidate outcomes

Reviewed 2026-12-02 under the user's authorization to process the issues, edit Wikidata and merge supported changes without manually running Actions. Admission and classification were assessed individually using existing issue research, primary documentation, Wikidata name/alias/URL checks and live catalog identity checks.

| Issue | Approved | Rejected | In review | Implementation |
|---|---:|---:|---:|---|
| [#392](https://github.com/SteveHedden/open-knowledge-graphs/issues/392) | 10 | 0 | 0 | PR #400 |
| [#393](https://github.com/SteveHedden/open-knowledge-graphs/issues/393) | 12 | 0 | 0 | PR #401 |
| [#394](https://github.com/SteveHedden/open-knowledge-graphs/issues/394) | 6 | 0 | 1 | Changes accompanying this audit |
| [#395](https://github.com/SteveHedden/open-knowledge-graphs/issues/395) | 4 | 2 | 1 | PR #398 |
| [#396](https://github.com/SteveHedden/open-knowledge-graphs/issues/396) | 4 | 8 | 0 | PR #399 |
| [#397](https://github.com/SteveHedden/open-knowledge-graphs/issues/397) | 0 | 11 | 0 | Rejected; closed as not planned |
| Total | 36 | 21 | 2 | 59 accounted for |

All 36 approved additions reuse existing Wikidata items; none requires a new item or merge. SourceInclusion exceptions admit these named resources without changing biological P31/P279 facts to force ingestion. Their supported descriptions/titles receive 35 Life Sciences reviews and one Environment & Agriculture review (horticultural tulip cultivar groups); no unsupported tool/activity tags are added. Existing Wikidata claims, references, qualifiers and ranks are preserved.

The two holds are substantive unresolved questions, not pending merge permission:

- ICTV taxonomy Q2528057 overlaps catalog Q138362375. Resolve BLOD-source identity while preserving separately modeled database Q111974386 and the scheme/database distinction evidenced by item histories.
- Judd system Q28454585 needs stronger evidence of a distinct reusable classification and its edition boundary. The publisher and inspected coauthor-hosted chapter establish a textbook treatment; the scan's filename is inconsistent with references inside it. Do not infer an edition or create an inclusion from that alone.

The 21 rejected candidates are generic concepts/topics/methods, an unverified standalone Sarcopterygii artifact, or chocolate types/products that entered the candidate set through a subclass path. Their taxonomy-related ancestry alone does not qualify them. No food-type merges or broad Wikidata cleanup were performed.

## Publication remains pending

No manual Actions, refresh or deploy was invoked. Let the scheduled refresh publish. The accompanying live snapshot records which of the 36 are still absent. Approved is not Included: verify every accepted QID's live catalog identity, search presence, detail page, metadata, links, type, classifications and duplicate absence before marking Included or closing its issue. Issues #392–396 therefore remain open; #394–395 also retain their documented holds.

Per-batch outcome files and Wikidata receipt JSON files in this directory contain primary sources, exact edit diffs, read-back preservation checks and local validation evidence. Generated staging datasets are excluded from the source changes.
