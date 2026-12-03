---
name: work-okg-issue
description: Investigate and resolve Open Knowledge Graphs GitHub issues, including resource inclusion, Wikidata metadata, ingestion, and website fixes. Use when asked to investigate or implement an OKG issue.
---

# Work an OKG issue

Work toward the outcome requested in the issue and the user's instructions. An
investigation request calls for findings and a concrete proposed action; an
implementation request calls for completing and verifying the authorized change.
Keep work bounded to the issue or explicitly assigned batch.

Paths below are relative to this skill. The repository root is `../..`.

## Where guidance lives

- [Contributor guide](../../docs/adding-resources-through-wikidata.md): inclusion
  policy, identity checks, sourcing, and resource metadata procedures. Read this
  for resource admission or Wikidata work. Reference its policy rather than
  maintaining another copy of the inclusion rules in this skill.
- [README](../../README.md): repository setup and build workflows. Read the
  sections relevant to the requested change.
- [sources.ttl](../../sources.ttl): machine-readable import configuration. Inspect
  the relevant `SourceClassMapping`, `SourceInclusion`, `SourceExclusion`, or
  `SourcePropertyMapping` entries when determining actual import behavior. This
  file also contains job-source configuration; it is not a prose policy guide.
- [Importer](../../scripts/fetch_data.py) and
  [configuration loader](../../scripts/semantic_config.py): how that configuration
  is executed. Inspect these when investigating an ingestion mismatch.

If the guide and implementation disagree, identify the specific discrepancy.
Do not silently reinterpret policy or change Wikidata facts to fit the importer.

## Investigate the issue

Read the issue, comments, linked evidence, and existing implementation before
repeating research. Check whether another change already resolved the problem.
Prior research notes and agent conclusions are leads to verify, not new policy
or automatic authorization.

Determine which work is needed:

- **Resource inclusion:** resolve the resource's identity, aliases, existing
  Wikidata item and OKG coverage. Apply the contributor guide's alternative
  inclusion routes and shared checks. State the supported route and evidence,
  or the specific unresolved question. A proposed individual inclusion is not
  an already accepted exception.
- **Metadata correction:** compare current Wikidata claims with primary sources
  and the issue's proposed correction. Distinguish the resource from its
  organization, and verify license, release, and download claims for the actual
  artifact concerned.
- **Missing or stale OKG content:** determine whether the gap is upstream data,
  import selection, field mapping, refresh state, or detail-page eligibility.
  Catalog membership and having a published detail page are separate outcomes.
- **Code, website, or jobs issue:** inspect the relevant code and configuration;
  do not impose the resource-admission process on an unrelated bug.

Use current primary sources for disputed facts. Preserve established decisions
unless new evidence or the user's instruction calls for reconsidering them.

## Carry out the appropriate change

Use the user's existing authorization; do not repeatedly ask for approval that
has already been given. Reading an issue or invoking this skill does not by itself
authorize Wikidata edits, public comments, issue closure, merging, or deployment.
Complete the concrete investigation or proposed fix before requesting any
missing authorization needed for the next action.

For Wikidata changes, follow the contributor guide and the authenticated editing
workflow available in the environment. Check the current item immediately before
editing, preserve unrelated statements, supply appropriate references, and retain
revision links for verification. If editing access is unavailable, prepare the
specific proposed changes and report that dependency.

For repository changes, modify the maintained inputs or code rather than treating
generated catalog files as the durable fix. Inspect the current working tree and
preserve other people's changes. Run the checks appropriate to the affected path.
Keep private audits, credentials, and ignored local reports out of public patches
and issue comments.

## Verify and finish

Verify the result at the stage the task requires:

- **Wikidata edited:** read back the affected claims and retain revision evidence.
- **Repository fixed:** inspect the diff and run relevant tests or validation.
- **Imported:** check the refreshed catalog record.
- **Published:** check the live page or published dataset requested by the issue.

Do not describe an upstream edit as a deployed website update. Do not mark a
resource Included until it is verified in the published OKG catalog, as required
by the contributor guide. Close or update an issue only within the authorized
scope, with evidence for what is actually complete.

Report the finding, action taken, verification, and any remaining dependency.
If a human decision is needed, state the exact decision and supporting evidence.
If waiting for a refresh or another worker, leave a clear handoff rather than
repeating research or polling indefinitely. Stop when the requested outcome is
verified or when further progress needs that specific dependency; do not expand
into a general catalog audit or an ongoing hygiene loop.
