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
