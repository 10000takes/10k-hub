-- Keep delivery failures in communication history without treating them as replies.
ALTER TABLE sales_communications ADD COLUMN message_kind TEXT NOT NULL DEFAULT 'message';

UPDATE sales_communications SET message_kind='delivery_failure'
WHERE provider='gmail' AND direction='received'
  AND (lower(from_email) LIKE 'postmaster@%' OR lower(from_email) LIKE 'mailer-daemon@%'
    OR lower(from_email) LIKE 'mail-daemon@%')
  AND (
  lower(subject) LIKE 'undeliverable:%'
  OR lower(subject) LIKE 'delivery status notification%failure%'
  OR lower(subject) LIKE 'delivery has failed%'
  OR lower(subject) LIKE 'mail delivery failed%'
  OR lower(subject) LIKE 'returned mail:%'
  OR lower(subject) LIKE 'failure notice:%'
);

-- An automatic promotion caused only by a delivery failure is still a
-- contacted opportunity. Preserve the lead and all company research.
UPDATE sales_records AS lead SET stage='Contacted',
  data_json=json_set(CASE WHEN json_valid(data_json) THEN data_json ELSE '{}' END,'$.stage','Contacted'),
  updated_at=datetime('now')
WHERE lead.entity_type='lead' AND lead.stage='In Discussion' AND lead.id LIKE 'reply-lead:%'
  AND EXISTS (SELECT 1 FROM sales_record_companies rc JOIN sales_communications failure
    ON failure.company_id=rc.company_id
    WHERE rc.record_id=lead.id AND failure.message_kind='delivery_failure')
  AND NOT EXISTS (SELECT 1 FROM sales_record_companies rc JOIN sales_communications reply
    ON reply.company_id=rc.company_id
    WHERE rc.record_id=lead.id AND reply.provider='gmail' AND reply.direction='received'
      AND reply.message_kind='message' AND reply.deleted_at IS NULL
      AND EXISTS (SELECT 1 FROM sales_communications sent
        WHERE sent.company_id=reply.company_id AND sent.gmail_thread_id=reply.gmail_thread_id
          AND sent.provider='gmail' AND sent.direction='sent' AND sent.deleted_at IS NULL
          AND sent.occurred_at<=reply.occurred_at));

-- One actionable task per failed delivery, including historical notices.
INSERT OR IGNORE INTO sales_follow_up_tasks
  (id,company_id,record_id,contact_id,source_communication_id,task_type,title,notes,
   assigned_to,due_at,status,generated_by,dedupe_key,created_by,created_at,updated_at)
SELECT 'gmail-delivery-failure:'||c.gmail_message_id,c.company_id,
  (SELECT r.id FROM sales_records r JOIN sales_record_companies rc ON rc.record_id=r.id
    WHERE rc.company_id=c.company_id AND r.entity_type IN ('lead','prospect')
    ORDER BY CASE WHEN r.entity_type='lead' THEN 0 ELSE 1 END,r.created_at LIMIT 1),
  NULL,c.id,'delivery_failure','Correct failed email address',
  'Delivery failed. Verify the recipient address and find a valid contact before retrying. Review the notice in Gmail; do not resend to the failed address.',
  '',date('now','-6 hours'),'open','gmail_sync','gmail-delivery-failure:'||c.gmail_message_id,
  'gmail_sync',datetime('now'),datetime('now')
FROM sales_communications c
WHERE c.provider='gmail' AND c.direction='received' AND c.message_kind='delivery_failure'
  AND c.company_id IS NOT NULL AND c.deleted_at IS NULL;
