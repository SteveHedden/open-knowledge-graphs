# ICTV taxonomy reconciliation

Related to #395. Status: taxonomy duplicate reconciled and metadata verified;
publication and live checks pending.

The decisive evidence is the consolidated
[BLOD source record](https://github.com/sanalatif0806/BLOD/blob/master_updated/WebApp/backend/BLOD.json):
identifier `ictv`, title `ICTV Virus Taxonomy`, description identifying the official
virus classification, and the historical ICTV website. It has no namespace,
triples, SPARQL endpoint or full-download link identifying a separate RDF artifact.
Its Q138494179 already redirects to the used OKG identity Q138362375.

Compare this with the publisher's [taxonomy browser](https://ictv.global/taxonomy)
and [Master Species Lists](https://ictv.global/msl): the downloadable spreadsheets
and browser expose the official classification. Q2528057 described this same
ICTV taxonomy. The evidence supports a duplicate reconciliation, not an additional
catalog listing.

Merged Q2528057 into existing catalog item Q138362375; the target retained the
catalog identity and all source claims/sitelinks were checked after merge.
[Merge revision 2577367034](https://www.wikidata.org/w/index.php?title=Q138362375&oldid=2577367034).
The old item resolves to the target. Q111974386, the taxonomy database, was not
edited or merged. The 2023 scheme/database separation remains intact.

[Verified enrichment, revision 2577367048](https://www.wikidata.org/w/index.php?title=Q138362375&diff=2577367048&oldid=2577367034):
meaningful official-classification description, sourced biological-taxonomy class
Q8269924, preferred current taxonomy homepage, and Master Species List documentation.
Prior statements were preserved; no license or release identifier was inferred.
The existing supported class mapping admits the taxonomy without an exception.
Accepted domain: Life sciences. Stable URL: `/resource/en-q138362375/`.

The current [OLS record](https://www.ebi.ac.uk/ols4/api/ontologies/ictv) points to
EVORA's newer ontology, and ICTV's [official API announcement](https://ictv.global/node/3475)
explicitly describes transforming taxonomy data into an ontology. That is not
sufficient to reinterpret the historical BLOD item as the newer EVORA artifact.
Do not merge the database, taxonomy and OWL conversion solely because they share
names or underlying taxon data.

Two classification reviews imported successfully; 37 relevant local tests passed.
The current homepage returned HTTP 200 and passed production content eligibility.
No Actions manually dispatched. After publication verify the retained QID/URL,
taxonomy type, description, domain, access links, search visibility and absence
of duplicate source Q2528057. #395 remains open until these checks pass; unrelated
candidate rejection decisions are unchanged.
