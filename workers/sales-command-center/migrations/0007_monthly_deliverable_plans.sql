-- Store each month's committed deliverable list separately from the reusable
-- deliverable definitions and from that month's completion progress.
CREATE TABLE IF NOT EXISTS deliverable_monthly_plans (
  month TEXT PRIMARY KEY CHECK (month GLOB '????-??'),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS deliverable_monthly_plan_items (
  month TEXT NOT NULL REFERENCES deliverable_monthly_plans(month) ON DELETE CASCADE,
  definition_id TEXT NOT NULL REFERENCES deliverable_definitions(id) ON DELETE CASCADE,
  monthly_commitment INTEGER NOT NULL CHECK (monthly_commitment >= 0),
  active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (month, definition_id)
);
CREATE INDEX IF NOT EXISTS idx_deliverable_monthly_plan_items_definition
  ON deliverable_monthly_plan_items(definition_id, month, active);
