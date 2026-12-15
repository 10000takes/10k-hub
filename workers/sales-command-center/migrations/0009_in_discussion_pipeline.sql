-- Contacted is now the first lead stage. Preserve the indexed column and JSON.
UPDATE sales_records SET stage='Contacted',
  data_json=json_set(CASE WHEN json_valid(data_json) THEN data_json ELSE '{}' END,'$.stage','Contacted')
WHERE entity_type='lead' AND stage='New';

UPDATE sales_records SET data_json=json_set(data_json,'$.previous_pipeline_stage','Contacted')
WHERE entity_type='lead' AND json_valid(data_json)
  AND json_extract(data_json,'$.previous_pipeline_stage')='New';

-- A reply only counts when the same company has an earlier sent message in
-- the same Gmail thread. Keep proposals and closed deals at their stages.
UPDATE sales_records AS lead SET stage='In Discussion',
  data_json=json_set(CASE WHEN json_valid(data_json) THEN data_json ELSE '{}' END,'$.stage','In Discussion')
WHERE lead.entity_type='lead' AND lead.stage='Contacted'
  AND EXISTS (SELECT 1 FROM sales_record_companies rc
    JOIN sales_communications reply ON reply.company_id=rc.company_id
    WHERE rc.record_id=lead.id AND reply.provider='gmail' AND reply.direction='received'
      AND reply.deleted_at IS NULL
      AND EXISTS (SELECT 1 FROM sales_communications sent
        WHERE sent.provider='gmail' AND sent.company_id=reply.company_id
          AND sent.gmail_thread_id=reply.gmail_thread_id AND sent.direction='sent'
          AND sent.deleted_at IS NULL AND sent.occurred_at<=reply.occurred_at));

-- Contacted prospects with a recorded reply become leads, without creating a
-- second opportunity for a company that already has one.
INSERT OR IGNORE INTO sales_records
  (id,entity_type,name,stage,industry,status,monthly_revenue,total_value,probability,
   next_follow_up,contract_end,last_contact,data_json,created_at,updated_at)
SELECT 'reply-lead:'||p.id,'lead',c.name,'In Discussion',c.industry,'open',
  p.monthly_revenue,p.total_value,20,NULL,NULL,
  (SELECT MAX(reply.occurred_at) FROM sales_communications reply
   WHERE reply.company_id=c.id AND reply.provider='gmail' AND reply.direction='received'
     AND reply.deleted_at IS NULL),
  json_set(CASE WHEN json_valid(p.data_json) THEN p.data_json ELSE '{}' END,
    '$.company_name',c.name,'$.stage','In Discussion','$.status','open','$.probability',20),
  datetime('now'),datetime('now')
FROM sales_records p JOIN sales_record_companies prc ON prc.record_id=p.id
JOIN sales_companies c ON c.id=prc.company_id
WHERE p.entity_type='prospect'
  AND NOT EXISTS (SELECT 1 FROM sales_records existing
    LEFT JOIN sales_record_companies erc ON erc.record_id=existing.id
    WHERE existing.entity_type='lead' AND (erc.company_id=c.id OR lower(existing.name)=lower(c.name)))
  AND EXISTS (SELECT 1 FROM sales_communications reply
    WHERE reply.company_id=c.id AND reply.provider='gmail' AND reply.direction='received'
      AND reply.deleted_at IS NULL
      AND EXISTS (SELECT 1 FROM sales_communications sent
        WHERE sent.provider='gmail' AND sent.company_id=c.id
          AND sent.gmail_thread_id=reply.gmail_thread_id AND sent.direction='sent'
          AND sent.deleted_at IS NULL AND sent.occurred_at<=reply.occurred_at));

INSERT OR IGNORE INTO sales_record_companies (record_id,company_id,created_at)
SELECT 'reply-lead:'||p.id,rc.company_id,datetime('now')
FROM sales_records p JOIN sales_record_companies rc ON rc.record_id=p.id
JOIN sales_records lead ON lead.id='reply-lead:'||p.id
WHERE p.entity_type='prospect';

INSERT OR IGNORE INTO sales_research_sources
  (id,record_id,source_type,title,url,fact_summary,confidence,captured_at,added_by)
SELECT 'reply-source:'||source.id,'reply-lead:'||source.record_id,
  source.source_type,source.title,source.url,source.fact_summary,
  source.confidence,source.captured_at,source.added_by
FROM sales_research_sources source JOIN sales_records lead
  ON lead.id='reply-lead:'||source.record_id;

-- An engaged company should no longer receive a generic unanswered-outreach
-- draft, including when Cody sent a later message in the conversation.
UPDATE sales_follow_up_tasks AS task SET status='cancelled',
  cancelled_at=datetime('now'),updated_at=datetime('now')
WHERE task.status='open' AND task.generated_by='gmail_sync'
  AND EXISTS (SELECT 1 FROM sales_communications reply
    WHERE reply.company_id=task.company_id AND reply.provider='gmail'
      AND reply.direction='received' AND reply.deleted_at IS NULL
      AND EXISTS (SELECT 1 FROM sales_communications sent
        WHERE sent.provider='gmail' AND sent.company_id=reply.company_id
          AND sent.gmail_thread_id=reply.gmail_thread_id AND sent.direction='sent'
          AND sent.deleted_at IS NULL AND sent.occurred_at<=reply.occurred_at));
