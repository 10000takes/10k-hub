-- One reservation per source send prevents scheduled runs from creating duplicate drafts.
-- A pending/needs_review reservation is never retried automatically after an
-- ambiguous Gmail API result; an administrator must reconcile it first.
CREATE TABLE IF NOT EXISTS sales_gmail_follow_up_drafts (
  source_communication_id TEXT PRIMARY KEY REFERENCES sales_communications(id) ON DELETE CASCADE,
  task_id TEXT NOT NULL REFERENCES sales_follow_up_tasks(id) ON DELETE CASCADE,
  gmail_draft_id TEXT,
  gmail_message_id TEXT,
  status TEXT NOT NULL CHECK (status IN ('pending','created','needs_review')),
  error_summary TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sales_gmail_follow_up_drafts_status ON sales_gmail_follow_up_drafts(status,updated_at);
