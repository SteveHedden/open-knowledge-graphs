# QLever detail-page prerequisite — #417

Existing QLever identity Q111016295 was already in the software catalog but its
English description, `SPARQL engine`, failed the page-content check. Updated it to
`SPARQL query engine for large RDF knowledge graphs`, supported by the
[official project README](https://github.com/ad-freiburg/qlever) and
[public QLever service](https://qlever.dev/).

[Verified description-only diff](https://www.wikidata.org/w/index.php?title=Q111016295&diff=2577474497&oldid=2560316592).
Read-back confirmed that claims, other descriptions, labels, aliases and sitelinks
were preserved. No duplicate item or admission-rule change was needed.

Updated the classification review for the new description: Technology & Web,
SPARQL Tooling, supports SPARQL and RDF. RDF uses the existing canonical vocabulary
resource identity, not a newly invented tool entity. Earlier review history remains.

Local verification: original description fails and corrected description passes
production content eligibility; official homepage returns HTTP 200 (redirecting to
`https://qlever.dev/wikidata`) and passes usable-content checks; detail HTML renders.
The live `/software/qlever/` URL still returns 404 before refresh/publication.

No Actions dispatched. Keep #417 open until the scheduled refresh imports the new
description, applies the compatible review and publishes the detail page; verify
listing/search links resolve to it before closing.
