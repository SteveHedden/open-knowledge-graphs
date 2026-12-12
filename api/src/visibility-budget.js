// Progress can extend the idle allowance, never the hard deadline.
export function visibilityBudget({idleMs = 600000, maxMs = 1200000, now = Date.now} = {}) {
  if (![idleMs, maxMs].every(n => Number.isFinite(n) && n > 0)) {
    throw new Error('Visibility timeouts must be positive finite milliseconds');
  }
  const started = now(), hardDeadline = started + maxMs;
  let idleDeadline = started + idleMs, best = Infinity;
  return {
    get deadline() { return Math.min(idleDeadline, hardDeadline); },
    get elapsedMs() { return now() - started; },
    progress(remaining) {
      if (remaining < best) {
        best = remaining;
        idleDeadline = now() + idleMs;
      }
    },
  };
}
