# Nightly catalog refresh scheduler

This separate Cloudflare Worker addresses [issue #586](https://github.com/openknowledgegraphs/open-knowledge-graphs/issues/586): GitHub's native cron has created runs hours after the requested time. The Worker dispatches `refresh-catalog-data.yml` on `main`; the existing successful-batch publication trigger stays unchanged. It does not run acquisition or publication itself, and cannot guarantee GitHub runner availability or a successful refresh.

The committed configuration is **disabled, with no cron triggers**. Merging this code alone does not change the current nightly schedule. No public HTTP trigger is exposed and no catalog/API deployment is required.

## Operation

After activation, use `17,27,37 6 * * *`: 00:17 Costa Rica, with follow-up checks at 00:27 and 00:37 (Costa Rica stays on UTC-6). A tick delayed by more than 30 minutes is rejected, rather than starting an old nightly run at an arbitrary time.

One Durable Object serializes all ticks. A durable record keyed by local calendar date is stored **before** the dispatch request. The Worker:

- Treats an existing combined batch created since local midnight as coverage for the day, even if it failed. Failed refreshes require a deliberate retry rather than a daily retry loop.
- Waits if a resource, software, jobs, or combined refresh is active, queued or waiting on `main`, including runs from previous days. Checks fail closed if GitHub is unavailable, data is malformed, or pagination exceeds its bound.
- Sends at most one automatic POST per date. GitHub's accepted response is recorded with its run ID when available. The optional `scheduler_key` workflow input sets a stable daily run title so a later tick can reconcile a lost response.
- Never blindly retries a timed-out POST, a server error, or an interrupted attempt: the request might have reached GitHub. It looks for the matching run and otherwise reports `needs-review`. A crash after saving the attempt but before sending may therefore require a manual recovery.
- Logs outcomes and reports ambiguous/rejected dispatches, or an active refresh still blocking the final tick, as failed scheduled events. A GitHub permission/rate-limit rejection is not automatically resent that day.

An independently dispatched manual run can race the scheduler's last read. Existing workflow concurrency serializes those runs but does not deduplicate them. Avoid manual dispatch during the brief trigger window; this scheduler does not claim exactly-once execution across independent callers. It also cannot prevent retries deliberately requested by maintainers.

## Local validation

From the repository root:

```sh
npm --prefix scheduler test
```

All HTTP and persistent state in these tests are mocked; they cannot start Actions. The CI workflow runs these tests too. Use the repository's locked Wrangler installation for an offline bundle check:

```sh
npm ci --prefix api
api/node_modules/.bin/wrangler deploy --config scheduler/wrangler.toml --dry-run --outdir /tmp/okg-scheduler-bundle
```

Do not supply production credentials to a local scheduled-handler invocation: an enabled invocation would dispatch a real workflow.

## Credential and staged activation

Use a dedicated fine-grained GitHub token restricted to `openknowledgegraphs/open-knowledge-graphs`, with **Actions: read and write**. Keep an owner and expiry/rotation reminder for this credential. Do not copy a developer's general-purpose CLI token. Store it only as the Worker's `GITHUB_TOKEN` secret; never put it in Wrangler vars, git, logs, or command arguments. A GitHub App installation token can also authorize dispatch, but refreshing short-lived tokens would need separate implementation.

After code review and approval to deploy:

1. Merge the workflow input/run-title change and this disabled scheduler. Confirm the GitHub workflow on `main` supports `scheduler_key`.
2. Deploy the disabled Worker (no triggers) and its SQLite Durable Object migration:
   `api/node_modules/.bin/wrangler deploy --config scheduler/wrangler.toml`
3. Set its secret interactively:
   `api/node_modules/.bin/wrangler secret put GITHUB_TOKEN --config scheduler/wrangler.toml`
4. Prepare a cutover PR removing only `on.schedule` from `.github/workflows/refresh-catalog-data.yml`, setting `ENABLED = "true"` and `crons = ["17,27,37 6 * * *"]` here, and updating the schedule assertions in `tests/test_refresh_coordination.py` and `scheduler/test/scheduler.test.js` plus `docs/independent-refreshes.md`. Keep `workflow_dispatch`, the reusable jobs, and publication behavior intact. Review before merging.
5. Between trigger windows, after the cron removal is on `main`, check that no old scheduled/queued refresh remains. Deploy the enabled Worker from the reviewed cutover commit. Do not leave both cron systems active. Allow for Cloudflare trigger propagation (up to 15 minutes); avoid cutting over immediately before 00:17.
6. Observe the first natural nightly tick: verify its daily title, one batch run ID, start time, three refresh jobs, and publication outcome. Follow-up ticks should reuse the receipt, not dispatch again. Check scheduled-event logs and actual GitHub creation times for a week before closing #586. Testing the dispatch sooner requires explicit authorization to start that workflow.

The current PR intentionally stops before step 2; deployment and credential provisioning are separate activation work. A PR or local test does not establish that the scheduler is live.

## Recovery and rollback

For `uncertain`, `needs-review`, or `attempting`, inspect GitHub runs for `Nightly catalog refresh YYYY-MM-DD` and the refresh logs first. Do not delete or reset the date record merely because a run is not yet listed. If a maintainer establishes that no request was accepted, they can manually dispatch the combined workflow; the scheduler will not resend an unresolved request automatically. This is a deliberate at-most-once dispatch policy, prioritizing avoiding duplicate expensive batches over automatically retrying uncertain network outcomes.

For a rejected credential, replace the secret; manually retry the day's workflow only after inspecting the recorded HTTP status and GitHub runs. Subsequent dates use the replacement secret normally. Records are small and retained for audit; no cleanup task is required for this low daily volume.

To pause, deploy `ENABLED = "false"` with `crons = []`. Keep manual refresh available. To restore GitHub scheduling, disable the Worker first, allow trigger propagation, then restore `17 6 * * *` in the GitHub workflow and matching tests/docs. Do not delete the Durable Object namespace or migration history: retained attempts protect against duplicate dispatch after a restart or rollback.

References: [Cloudflare cron triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/), [GitHub workflow dispatch API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event).
