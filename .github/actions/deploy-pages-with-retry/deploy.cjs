module.exports = async function deploy({ github, context, core, artifactName, phase = "deploy",
  runAttempt = process.env.GITHUB_RUN_ATTEMPT,
  sleep = ms => new Promise(resolve => setTimeout(resolve, ms)), now = Date.now,
  timeout = 600000 }) {
  if (!context.runId || !runAttempt || !artifactName) throw new Error('Missing deployment identity inputs');
  if (!/^[a-z0-9-]+$/.test(phase)) throw new Error('Invalid deployment phase');
  let artifact;
  for (let read = 0; read < 24; read++) {
    const artifacts = await github.paginate(github.rest.actions.listWorkflowRunArtifacts,
      { ...context.repo, run_id: context.runId, per_page: 100 });
    const matches = artifacts.filter(a => a.name === artifactName && !a.expired);
    if (matches.length > 1) throw new Error(`Ambiguous artifact named ${artifactName}`);
    if (matches.length === 1 && matches[0].size_in_bytes) { artifact = matches[0]; break; }
    core.info(`Waiting for uploaded artifact ${artifactName} to become readable (${read + 1}/24)`);
    await sleep(5000);
  }
  if (!artifact) throw new Error(`Artifact ${artifactName} did not become readable`);
  // Use a real repository commit, not a random SHA-shaped string. Each tagged
  // marker has the source tree unchanged and a distinct deployment identity.
  const { data: source } = await github.rest.git.getCommit({ ...context.repo, commit_sha: context.sha });
  const idToken = await core.getIDToken();
  core.setSecret(idToken);
  for (let attempt = 1; attempt <= 3; attempt++) {
    const marker = `pages-attempt/${context.runId}-${runAttempt}-${artifact.id}-${phase}-${attempt}`;
    const { data: commit } = await github.rest.git.createCommit({
      ...context.repo, message: `Pages delivery ${marker}`, tree: source.tree.sha, parents: [context.sha]
    });
    await github.rest.git.createRef({ ...context.repo, ref: `refs/tags/${marker}`, sha: commit.sha });
    const version = commit.sha;
    // Never repeat an ambiguous POST: a lost response may still have deployed.
    const { data } = await github.request('POST /repos/{owner}/{repo}/pages/deployments', {
      ...context.repo, artifact_id: artifact.id, pages_build_version: version, oidc_token: idToken
    });
    if (!data.id || !data.page_url) throw new Error('Pages returned incomplete deployment metadata');
    core.setOutput('deployment_id', String(data.id));
    core.info(`Pages artifact ${artifact.id}: deployment ${data.id}, build version ${version}`);
    const deadline = now() + timeout;
    let terminalFailure = false;
    let errors = 0;
    while (now() < deadline) {
      await sleep(5000);
      let status;
      try {
        const response = await github.request('GET /repos/{owner}/{repo}/pages/deployments/{pages_deployment_id}', {
          ...context.repo, pages_deployment_id: data.id
        });
        status = response.data.status;
        errors = 0;
      } catch (error) {
        // Status reads can be retried; creating a second deployment cannot.
        if (![404, 429, 500, 502, 503, 504].includes(error.status) || ++errors >= 10) throw error;
        continue;
      }
      if (status === 'succeed') {
        core.setOutput('page_url', data.page_url);
        return;
      }
      if (status === 'deployment_failed') { terminalFailure = true; break; }
      if (['deployment_content_failed', 'deployment_cancelled', 'deployment_lost'].includes(status)) {
        throw new Error(`Pages deployment ${data.id}: ${status}`);
      }
    }
    if (!terminalFailure) throw new Error(`Pages deployment ${data.id} did not finish before timeout; refusing duplicate deployment`);
    if (attempt === 3) throw new Error(`Pages deployment ${data.id} failed after three attempts`);
    await sleep(attempt * 30000);
  }
};
