import { embeddingProfile } from "./embedding-config.js";

export const LEGACY_READINESS_SCHEMA = `
CREATE TABLE IF NOT EXISTS vector_generations (
  generation_id TEXT PRIMARY KEY,
  namespace TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('seeding', 'ready', 'failed', 'retiring', 'retired')),
  vector_count INTEGER NOT NULL DEFAULT 0,
  ontology_count INTEGER NOT NULL DEFAULT 0,
  software_count INTEGER NOT NULL DEFAULT 0,
  mutation_ids TEXT NOT NULL DEFAULT '[]',
  retirement_mutation_ids TEXT NOT NULL DEFAULT '[]',
  started_at TEXT NOT NULL,
  verified_at TEXT,
  retired_at TEXT,
  failure_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_vector_generations_ready
  ON vector_generations (status, verified_at DESC);
`;

export const PROFILE_READINESS_SCHEMA = `
CREATE TABLE IF NOT EXISTS vector_profiles (
  profile_id TEXT PRIMARY KEY,
  index_name TEXT NOT NULL UNIQUE,
  model TEXT NOT NULL,
  dimensions INTEGER NOT NULL CHECK (dimensions > 0)
);
CREATE TABLE IF NOT EXISTS vector_profile_generations (
  profile_id TEXT NOT NULL REFERENCES vector_profiles(profile_id),
  generation_id TEXT NOT NULL,
  namespace TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('seeding', 'ready', 'failed', 'retiring', 'retired')),
  vector_count INTEGER NOT NULL DEFAULT 0,
  ontology_count INTEGER NOT NULL DEFAULT 0,
  software_count INTEGER NOT NULL DEFAULT 0,
  mutation_ids TEXT NOT NULL DEFAULT '[]',
  retirement_mutation_ids TEXT NOT NULL DEFAULT '[]',
  started_at TEXT NOT NULL,
  verified_at TEXT,
  retired_at TEXT,
  failure_reason TEXT,
  PRIMARY KEY (profile_id, generation_id)
);
CREATE INDEX IF NOT EXISTS idx_vector_profile_generations_ready
  ON vector_profile_generations (profile_id, status, verified_at DESC);
`;

// The legacy table remains authoritative ONLY for its fixed original profile.
// This preserves old Worker rollback without copying stale readiness between
// tables. All new profiles use a composite key and never consult legacy rows.
export function readinessQueries(profile = embeddingProfile()) {
  const table = profile.legacy ? "vector_generations" : "vector_profile_generations";
  const prefix = profile.legacy ? [] : [profile.id];
  const scope = profile.legacy ? "" : "profile_id = ? AND ";
  const columns = profile.legacy ? "" : "profile_id, ";
  const placeholders = profile.legacy ? "" : "?, ";
  const conflict = profile.legacy ? "generation_id" : "profile_id, generation_id";
  const query = (sql, params = []) => ({ sql, params: [...prefix, ...params] });
  return {
    schema: profile.legacy ? LEGACY_READINESS_SCHEMA : PROFILE_READINESS_SCHEMA,
    registration: profile.legacy ? null : {
      sql: `INSERT INTO vector_profiles (profile_id, index_name, model, dimensions)
            VALUES (?, ?, ?, ?) ON CONFLICT(profile_id) DO NOTHING`,
      params: [profile.id, profile.index, profile.model, profile.dimensions],
    },
    retiring: () => query(
      `SELECT generation_id, retirement_mutation_ids, failure_reason FROM ${table}
       WHERE ${scope}status = 'retiring'`),
    current: (generationId) => query(
      `SELECT generation_id, status, vector_count, ontology_count, software_count, verified_at
       FROM ${table} WHERE ${scope}generation_id = ? LIMIT 1`, [generationId]),
    latest: (except = null) => query(
      `SELECT generation_id, vector_count, verified_at FROM ${table}
       WHERE ${scope}status = 'ready'${except === null ? "" : " AND generation_id <> ?"}
       ORDER BY verified_at DESC LIMIT 1`, except === null ? [] : [except]),
    write: ({ generationId, status, counts, mutationIds, failureReason }, startedAt) => query(
      `INSERT INTO ${table} (${columns}generation_id, namespace, status, vector_count,
        ontology_count, software_count, mutation_ids, started_at, verified_at, failure_reason)
       VALUES (${placeholders}?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
       ON CONFLICT(${conflict}) DO UPDATE SET
        namespace = excluded.namespace, status = excluded.status,
        vector_count = excluded.vector_count, ontology_count = excluded.ontology_count,
        software_count = excluded.software_count, mutation_ids = excluded.mutation_ids,
        started_at = excluded.started_at, verified_at = excluded.verified_at,
        retirement_mutation_ids = '[]', retired_at = NULL,
        failure_reason = excluded.failure_reason`,
      [generationId, generationId, status, counts.total, counts.ontologies, counts.software,
       JSON.stringify(mutationIds), startedAt, status === "ready" ? new Date().toISOString() : null,
       failureReason ?? null]),
    retire: ({ generationId, status, mutationIds, failureReason }) => query(
      `INSERT INTO ${table} (${columns}generation_id, namespace, status, vector_count,
        ontology_count, software_count, mutation_ids, retirement_mutation_ids,
        started_at, verified_at, retired_at, failure_reason)
       VALUES (${placeholders}?, ?, ?, 0, 0, 0, '[]', ?, ?, NULL, ?, ?)
       ON CONFLICT(${conflict}) DO UPDATE SET status = excluded.status,
        retirement_mutation_ids = excluded.retirement_mutation_ids,
        retired_at = excluded.retired_at, failure_reason = COALESCE(${table}.failure_reason, excluded.failure_reason)`,
      [generationId, generationId, status, JSON.stringify(mutationIds), new Date().toISOString(),
       status === "retired" ? new Date().toISOString() : null, failureReason ?? null]),
  };
}
