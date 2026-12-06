// Retry only a terminal Pages service failure, never an in-flight or unknown deployment.
module.exports = async ({ github, context, core }) => {
  try {
    const { data } = await github.request(
      'GET /repos/{owner}/{repo}/pages/deployments/{pages_deployment_id}',
      { ...context.repo, pages_deployment_id: context.sha }
    );
    core.info(`Pages deployment status before retry: ${data.status || '(empty)'}`);
    return data.status === 'deployment_failed';
  } catch (error) {
    core.warning(`Cannot establish a terminal Pages failure; refusing retry (${error.status || 'request error'}).`);
    return false;
  }
};
