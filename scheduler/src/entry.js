import { DurableObject } from 'cloudflare:workers';
import worker, { RefreshCoordinator as Coordinator } from './index.js';

export class RefreshCoordinator extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.coordinator = new Coordinator(ctx, env);
  }
  fetch(request) { return this.coordinator.fetch(request); }
}

export default worker;
