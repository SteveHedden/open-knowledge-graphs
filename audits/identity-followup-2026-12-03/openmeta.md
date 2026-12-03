# OpenMeta identity and license reconciliation

Related to #407. Status: Approved; upstream changes verified; publication pending.

Reuse Q2025463 as the existing combined metadata-convention and supporting-software
identity. Do not manufacture a second item or erase its software history. It is
not OpenMetadata Q141668307, the similarly named OpenMETA modeling suite, or a
newer unrelated image-metadata library.

The [original archived project metadata](https://storage.googleapis.com/google-code-archive/v2/code.google.com/openmeta/project.json)
explicitly describes an OS X standard and Objective-C technology for interoperable
file tags/ratings using extended attributes. It identifies the project code
license as MIT, while the separate content-license field is empty.
The original author Tom Andersen's [AboutOpenMeta document](https://github.com/tonyxiao/OpenMeta/blob/4bb6e8cbf4cc908a5c049db4319bd9f2edac95d3/AboutOpenMeta.pdf)
explains that the project consists of formats, attribute names and conventions
alongside code to read/write/validate them. The repository is an unofficial mirror
of this original material, not a newly asserted official successor project.

This resolves the admission hold: both existing class claims can describe the
combined resource accurately. The direct metadata-scheme class Q41623316 already
maps to Schema. Free-software typing does not erase its documented convention.
Remove only the specific Q2025463 SourceExclusion; do not broaden class traversal
or remove GMX's separate standalone-component exclusion.

[Verified edit, revision 2577367043](https://www.wikidata.org/w/index.php?title=Q2025463&diff=2577367043&oldid=1739422184):

- Clarified the English description to identify both convention and software.
- Added primary references to the existing metadata-scheme statement.
- Retained MIT and its historical reference, adding the actual
  [source header](https://github.com/tonyxiao/OpenMeta/blob/4bb6e8cbf4cc908a5c049db4319bd9f2edac95d3/OpenMeta.h)
  and `P518 = source code (Q128751)`. Do not infer an unqualified license for all
  convention content from the project code license.
- Preferred the original project's [Google Code archive](https://code.google.com/archive/p/openmeta/)
  and added author documentation as P973. Historical URLs and source repository
  remain. No release date or current maintenance claim was invented.
- All unrelated claims, aliases, labels and sitelinks were preserved by read-back.

Accepted classification: Technology & Web. No tools or activities are inferred
from the imported description. Expected canonical URL: `/resource/openmeta/`.
The access URL returned HTTP 200 and passed production page-content eligibility.

Verification: two classification reviews imported successfully; 17 semantic
architecture tests, 17 classification-review tests and three standards tests
passed. The standards regression checks OpenMeta's combined classes, preservation
of the independent EDM Fashion Profile, and the continued GMX exclusion.

No Actions were manually dispatched. After publication verify one Q2025463 record,
Schema type, domain, access links, explicitly source-code-scoped license, search
and detail page before marking Included and completing #407.
