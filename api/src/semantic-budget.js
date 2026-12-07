// Operation limits, not a total Cloudflare invoice cap. Shared by every profile.
export const MAX_SEARCHES_PER_DAY = 1000;
export const MAX_SEED_TEXTS_PER_DAY = 5000;
export const MAX_VERIFY_QUERIES_PER_DAY = 200;
export const MAX_QUERY_CHARACTERS = 512;
export const USAGE_SCHEMA = `CREATE TABLE IF NOT EXISTS semantic_usage (
  scope TEXT NOT NULL,
  period TEXT NOT NULL,
  used INTEGER NOT NULL CHECK (used >= 0),
  PRIMARY KEY (scope, period)
);
CREATE INDEX IF NOT EXISTS idx_semantic_usage_period ON semantic_usage(period);`;

export function reservation(scope, period, amount, limit) {
  if (!Number.isSafeInteger(amount) || amount < 1 || !Number.isSafeInteger(limit) || limit < amount) {
    throw new Error('Invalid semantic usage reservation');
  }
  return {sql: `INSERT INTO semantic_usage(scope, period, used) VALUES (?, ?, ?)
    ON CONFLICT(scope, period) DO UPDATE SET used = semantic_usage.used + excluded.used
    WHERE semantic_usage.used + excluded.used <= ? RETURNING used`,
    params: [scope, period, amount, limit]};
}

export async function reserve(db, scope, period, amount, limit) {
  const q = reservation(scope, period, amount, limit);
  return Boolean(await db.prepare(q.sql).bind(...q.params).first());
}

export async function searchAllowance(env, request, query, now = new Date()) {
  if (query.length > MAX_QUERY_CHARACTERS) return 'query-too-long';
  if (!env.DB) return 'usage-budget-unavailable';
  try {
    const day = now.toISOString().slice(0, 10);
    // Reserve before either billable call. No refunds: failures and client limits
    // cannot cause more AI/query attempts than the account-wide daily allowance.
    if (!await reserve(env.DB, 'search', day, 1, MAX_SEARCHES_PER_DAY)) return 'daily-search-limit';
    const ip = request?.headers.get('CF-Connecting-IP') || 'unknown';
    const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(day + ':' + ip));
    const client = [...new Uint8Array(bytes)].map(x => x.toString(16).padStart(2, '0')).join('');
    if (!await reserve(env.DB, 'client:' + client, now.toISOString().slice(0, 16), 1, 20)) return 'client-search-limit';
    return null;
  } catch {
    return 'usage-budget-unavailable';
  }
}

const embeddings = new Map();
export function resetEmbeddingCache() { embeddings.clear(); }
export async function cachedEmbedding(model, text, load, now = Date.now()) {
  const key = JSON.stringify([model, text]);
  const cached = embeddings.get(key);
  if (cached && cached.expires > now) return cached.value;
  if (cached) embeddings.delete(key);
  const value = await load();
  if (embeddings.size >= 128) embeddings.delete(embeddings.keys().next().value);
  embeddings.set(key, {value, expires: now + 300000});
  return value;
}
