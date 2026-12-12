// A single Durable Object serializes ticks and remembers attempted dispatches.
export const REPOSITORY = 'openknowledgegraphs/open-knowledge-graphs';
export const WORKFLOW = 'refresh-catalog-data.yml';
export const BRANCH = 'main';
const API = `https://api.github.com/repos/${REPOSITORY}`;
const ACTIVE = ['queued', 'in_progress', 'waiting', 'pending', 'requested'];
const REFRESHES = new Set([WORKFLOW, 'update-resource.yml', 'update-software.yml', 'update-jobs.yml']);

export function scheduleDay(scheduledTime, now) {
  if (!Number.isFinite(scheduledTime) || !Number.isFinite(now)) throw new Error('Invalid clock');
  const date = new Date(scheduledTime);
  if (date.getUTCHours() !== 6 || ![17, 27, 37].includes(date.getUTCMinutes()) ||
      scheduledTime > now + 60_000 || now - scheduledTime > 30 * 60_000) {
    throw new Error('Tick outside the nightly dispatch window');
  }
  return date.toISOString().slice(0, 10);
}

function client(token, fetchImpl) {
  return async (path, body) => {
    // No automatic POST retries: a timeout may mean GitHub accepted the request.
    const response = await fetchImpl(API + path, {
      method: body === undefined ? 'GET' : 'POST',
      headers: { Accept: 'application/vnd.github+json', Authorization: `Bearer ${token}`,
        'User-Agent': 'okg-refresh-scheduler', 'X-GitHub-Api-Version': '2026-03-10',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      signal: AbortSignal.timeout(15_000),
      redirect: 'error',
    });
    return response;
  };
}

async function listRuns(request, path, query) {
  const runs = [];
  // Refuse to dispatch if the bounded scan cannot establish a complete view.
  for (let page = 1; page <= 10; page++) {
    const params = new URLSearchParams({ ...query, per_page: '100', page: String(page) });
    const response = await request(`${path}?${params}`);
    if (!response.ok) throw new Error(`GitHub run lookup failed (${response.status})`);
    const data = await response.json();
    if (!Array.isArray(data.workflow_runs) || data.workflow_runs.some(r =>
      !Number.isSafeInteger(r.id) || typeof r.status !== 'string' ||
      typeof r.path !== 'string' || typeof r.head_branch !== 'string' ||
      typeof r.event !== 'string' || typeof r.display_title !== 'string')) {
      throw new Error('Malformed GitHub run lookup');
    }
    runs.push(...data.workflow_runs);
    if (data.workflow_runs.length < 100) return runs;
  }
  throw new Error('GitHub run lookup exceeded pagination budget');
}

export async function tick({ storage, env, scheduledTime, now = Date.now(), fetchImpl = fetch }) {
  if (env.ENABLED !== 'true') return { outcome: 'disabled' };
  const day = scheduleDay(scheduledTime, now);
  if (!env.GITHUB_TOKEN) throw new Error('Missing scheduler GitHub credential');
  const key = `day:${day}`;
  const previous = await storage.get(key);
  if (['dispatched', 'covered', 'rejected'].includes(previous?.outcome)) return previous;
  const request = client(env.GITHUB_TOKEN, fetchImpl);
  const runs = await listRuns(request, `/actions/workflows/${WORKFLOW}/runs`, {
    branch: BRANCH, created: `>=${day}T06:00:00Z`,
  });
  const title = `Nightly catalog refresh ${day}`;
  const matching = runs.find(r => r.head_branch === BRANCH && r.display_title === title && r.event === 'workflow_dispatch');
  if (matching) {
    const result = { outcome: 'dispatched', day, runId: matching.id, reconciled: true };
    await storage.put(key, result);
    return result;
  }
  if (previous) {
    // The earlier POST could have succeeded before this process died or timed out.
    // An empty run list is not proof of rejection. Never resend automatically.
    return { ...previous, outcome: 'needs-review', reason: 'dispatch-not-yet-confirmed' };
  }
  const existing = runs.find(r => r.head_branch === BRANCH && ['schedule', 'workflow_dispatch'].includes(r.event));
  if (existing) {
    const result = { outcome: 'covered', day, runId: existing.id };
    await storage.put(key, result);
    return result; // A failed batch still counts: retry failures deliberately.
  }
  for (const status of ACTIVE) {
    const active = await listRuns(request, '/actions/runs', { branch: BRANCH, status });
    if (active.some(r => r.head_branch === BRANCH && r.status !== 'completed' &&
        REFRESHES.has(r.path.split('@')[0].split('/').at(-1)))) {
      return { outcome: 'waiting', day, reason: 'refresh-active' };
    }
  }
  // Persist BEFORE contacting GitHub. A process restart must not duplicate a POST.
  await storage.put(key, { outcome: 'attempting', day, attemptedAt: new Date(now).toISOString() });
  let response;
  try {
    response = await request(`/actions/workflows/${WORKFLOW}/dispatches`, {
      ref: BRANCH, inputs: { scheduler_key: day },
    });
  } catch {
    const result = { outcome: 'uncertain', day, reason: 'dispatch-response-unavailable' };
    await storage.put(key, result);
    return result;
  }
  let result;
  if (response.status === 200 || response.status === 204) {
    // A successful status is enough to prevent retries even if its body is lost.
    result = { outcome: 'dispatched', day };
    if (response.status === 200) {
      try {
        const body = await response.json();
        if (Number.isSafeInteger(body.workflow_run_id)) result.runId = body.workflow_run_id;
      } catch { /* Accepted request; retain the receipt without a run ID. */ }
    }
  } else {
    result = { outcome: response.status >= 400 && response.status < 500 ? 'rejected' : 'uncertain',
      day, reason: `dispatch-http-${response.status}` };
  }
  await storage.put(key, result);
  return result;
}
