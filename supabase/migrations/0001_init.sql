-- Fusion Build run ledger. Apply only after Oscar creates a Supabase project.
-- This file does not connect to Supabase.

CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY,
  input_hash TEXT NOT NULL,
  code_version TEXT NOT NULL,
  code_commit TEXT NOT NULL,
  family TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS pixels (
  run_id TEXT PRIMARY KEY REFERENCES runs (run_id),
  pixel_graph JSONB
);

CREATE TABLE IF NOT EXISTS results (
  run_id TEXT PRIMARY KEY REFERENCES runs (run_id),
  q_sci TEXT,
  q_eng TEXT,
  q_wall TEXT,
  evidence_label TEXT NOT NULL,
  outputs JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS receipts (
  run_id TEXT PRIMARY KEY REFERENCES runs (run_id),
  receipt_sha256 TEXT NOT NULL
);

ALTER TABLE runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE pixels ENABLE ROW LEVEL SECURITY;
ALTER TABLE results ENABLE ROW LEVEL SECURITY;
ALTER TABLE receipts ENABLE ROW LEVEL SECURITY;

-- No public write policies. Reads may be added later by the operator.
-- Absence of INSERT/UPDATE/DELETE policies means anonymous writes are denied.
