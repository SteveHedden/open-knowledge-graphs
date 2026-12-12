# Pull request validation

`Validate Catalog` keeps the `validate` check name and fails closed: unknown or
mixed changes use full catalog validation. Privacy checks always run.

Catalog-mention changes confined to the explicit allowlist in
`scripts/pr_validation_scope.py` run the complete jobs test suite directly from
the PR checkout. They do not rebuild all resource/software detail pages or run
unrelated API, MCP, and general regression suites. Changes to acquisition,
classification, dependencies, datasets, publishing, workflows, or the routing
policy itself still take the full path. Existing UI/homepage routes are retained.

The mention allowlist is loaded from the PR's base commit, so a PR cannot expand
its own fast-path eligibility. Renames consider both the removed and added path.
An absent base policy falls back to full validation.

Full validation also runs daily at 10:17 UTC and through manual dispatch, with
HEAD as the comparison baseline. These runs always bypass PR shortcuts. This
checks the combined main branch even when individual PRs use a smaller route.
Publication's existing candidate, manifest, API, and search checks are unchanged.

A measured full run took about 53 minutes: 18 minutes preparing the candidate,
15 on general regressions, and 16 on jobs tests. The mention route still runs the
16-minute jobs suite; it is not an instant check. Hosted-runner timings vary.
The CI-routing change itself must pass full validation before adoption.
