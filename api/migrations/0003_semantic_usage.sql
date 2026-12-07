CREATE TABLE IF NOT EXISTS semantic_usage (
  scope TEXT NOT NULL,
  period TEXT NOT NULL,
  used INTEGER NOT NULL CHECK (used >= 0),
  PRIMARY KEY (scope, period)
);
CREATE INDEX IF NOT EXISTS idx_semantic_usage_period ON semantic_usage(period);
