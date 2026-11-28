# Issue 307: six resource identities

Approved batch implemented 2026-11-28. Upstream edits verified by direct API readback; publication remains pending.

| Item | Decision / change | Verified revision |
| --- | --- | --- |
| BBGA Q4835039 | Preserve organization claims; remove erroneous classification-scheme parent from professional membership organisation Q123187679 | 2575912073 (parent) |
| Ccru Glossary Q141437339 | Retain glossary; precise description and official HTTP access page; preserve existing full-text link and unspecified license | 2575912093 |
| Compact Disc Audio track file Q1120915 | Explicit local scope exclusion; no upstream statement removed | unchanged |
| Critical Incident Technique Q1140525 | Preserve method statements; remove erroneous classification-scheme parent from market research Q913709 | 2575912078 (parent) |
| CRM AgriCommodities Q117427769 | Replace unreferenced instance of market research with sourced instance of business Q4830453 | 2575912088 |
| economic activity Q8187769 | Remove unreferenced instance of industry classification scheme | 2575912083 |

Both removed P279 edges and the removed P31 edges were unreferenced and unqualified. Each write used baserevid; unrelated property groups were checked unchanged on readback. No license was inferred.

## Evidence

- CRM services: https://crmagri.com/solutions — commercial market analysis and advisory services.
- Ccru original glossary: http://www.ccru.net/id(entity)/glossary.htm — HTTP returned 200 and the actual glossary text; HTTPS certificate verification failed. Existing P953 preserved; P856 uses working original HTTP URL.
- Publisher corroboration: https://www.urbanomic.com/chapter/ccru-glossary/ and https://www.urbanomic.com/contributor/ccru/.
- Economic activity vs classification: https://www.insee.fr/en/metadonnees/definition/c1632 .
- Critical Incident Technique: https://www.analytictech.com/mb870/readings/flanagan.pdf .
- BBGA: https://find-and-update.company-information.service.gov.uk/company/01209831 .
- CDA format documentation: https://www.sweetscape.com/010editor/repository/files/CDA.bt . This is a local scope decision, not a claim that metadata cannot occur in the format.

## Parent-class impact check

Read P31 claims for all 94 Taxonomy records in the 2026-11-28 catalog snapshot and traversed P279 ancestors for eight rounds using the Wikidata entity API. The broad SPARQL query timed out. The bounded API check identified these 16 entries with paths through the corrected classes; this is not an exhaustive global Wikidata impact count or a guarantee that every entry loses every alternate admission path. No individual statements on the additional entries were edited.

- British Business and General Aviation Association (Q4835039): Q123187679
- Consumer surplus for software products (Q5164721): Q913709
- Critical Incident Technique (Q1140525): Q913709
- CRM AgriCommodities (Q117427769): Q913709
- Extension:HitCounters (Q21677073): Q913709
- Haus Research (Q141248131): Q913709
- Institute for Systems Engineering (Q139965346): Q123187679
- NazarBazaar (Q34168555): Q913709
- Nielsen ratings (Q1618101): Q913709
- Q136083562 (Q136083562): Q913709
- Q95111323 (Q95111323): Q913709
- ROQUÉ Research Solutions (Q142071113): Q913709
- Securities information processor (Q119348591): Q913709
- Snapshots (Q95111373): Q913709
- SurveyMonkey (Q162852): Q913709
- Video Research's weekly, household-rating-based ranking of anime shows (Q43373298): Q913709

## Classification and publication

Ccru receives a future-description-bound `reviewed-empty` result. The glossary identity is verified, but the short text does not justify an approved domain/activity/tool assignment. This is a completed review without invented tags, not a deferred review. Existing review history is preserved.

The local exclusion is effective after merge and the normal resource refresh/publication. Upstream changes also require refreshed catalog data. Keep issue 307 open until live verification and remaining cohort review are complete.
