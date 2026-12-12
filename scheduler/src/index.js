import { tick } from './scheduler.js';

export class RefreshCoordinator {
  constructor(state, env) {
    this.state = state;
    this.env = env;
    this.queue = Promise.resolve();
  }

  async fetch(request) {
    if (request.method !== 'POST') return new Response('Method not allowed', { status: 405 });
    const { scheduledTime } = await request.json();
    const work = this.queue.then(() => tick({ storage: this.state.storage, env: this.env, scheduledTime }));
    this.queue = work.catch(() => {});
    return Response.json(await work);
  }
}

export default {
  // No public fetch endpoint; only the configured cron can invoke the coordinator.
  async scheduled(controller, env) {
    if (env.ENABLED !== 'true') return;
    const stub = env.REFRESH_COORDINATOR.get(env.REFRESH_COORDINATOR.idFromName('nightly-catalog'));
    const response = await stub.fetch('https://scheduler.internal/tick', {
      method: 'POST', body: JSON.stringify({ scheduledTime: controller.scheduledTime }),
    });
    if (!response.ok) throw new Error('Refresh coordinator failed');
    const result = await response.json();
    console.log(JSON.stringify({ component: 'refresh-scheduler', ...result }));
    if (['needs-review', 'uncertain', 'rejected'].includes(result.outcome) ||
        (result.outcome === 'waiting' && new Date(controller.scheduledTime).getUTCMinutes() === 37)) {
      throw new Error(`Nightly refresh requires attention: ${result.outcome}`);
    }
  },
};
