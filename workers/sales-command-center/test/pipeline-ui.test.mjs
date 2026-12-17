import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const { pipelineWork, pipelineMatches, comparePipelineRows, paginatePipeline } = runInNewContext(
  readFileSync(new URL('../../../assets/sales-pipeline.js', import.meta.url), 'utf8')
  +'\n({ pipelineWork, pipelineMatches, comparePipelineRows, paginatePipeline })',
);
const today = '2026-12-02';
const sent = '2026-12-01T16:00:00Z';

test('attention order uses replies, Chicago due dates, and the existing follow-up data', () => {
  const items = [
    ['unscheduled', { gmail_last_sent_at: sent }],
    ['awaiting', { gmail_last_sent_at: sent, pipeline_tasks: [{ due_at: '2026-12-05' }] }],
    ['today', { next_follow_up: today }],
    ['overdue', { next_follow_up: '2026-12-04', pipeline_tasks: '[{"due_at":"2026-12-01"}]' }],
    ['replied', { gmail_last_sent_at: sent, gmail_last_reply_at: '2026-12-01T18:00:00Z', next_follow_up: '2026-12-01' }],
  ].map(([name, record]) => ({ name, record: { id: name }, ...pipelineWork(record, {}, today) }));
  assert.deepEqual(items.sort((a,b)=>comparePipelineRows(a,b,'attention',1)).map(item=>item.status),
    ['replied','overdue','today','awaiting','unscheduled']);
  assert.equal(items.sort((a,b)=>comparePipelineRows(a,b,'priority',1))[0].status, 'replied');
  assert.equal(pipelineWork({ gmail_last_sent_at: sent, gmail_last_reply_at: '2026-11-30T23:00:00Z' }, {}, today).status, 'unscheduled');
  assert.equal(pipelineWork({ gmail_last_sent_at: sent, resend_last_sent_at: '2026-12-02T15:00:00Z' }, {}, today).last, '2026-12-02T15:00:00Z');
  assert.equal(pipelineWork({ gmail_last_sent_at: sent, manual_last_contact_at: '2026-12-03T12:00:00Z' }, {}, today).last, '2026-12-03T12:00:00Z');
});

test('Not Now stays out of reply and overdue attention statuses', () => {
  const work = pipelineWork({ stage: 'Not Now', next_follow_up: '2026-12-01', gmail_last_reply_at: '2026-12-02T18:00:00Z' }, {}, today);
  assert.equal(work.status, '');
  assert.equal(work.priority, 5);
});

test('newer manual outreach supersedes an old saved follow-up date without hiding open tasks', () => {
  const northland = pipelineWork({
    next_follow_up: '2025-12-11',
    manual_last_contact_at: '2026-12-15T12:00:00Z',
  }, {}, '2026-12-17');
  assert.equal(northland.last, '2026-12-15T12:00:00Z');
  assert.equal(northland.staleManualDate, '2025-12-11');
  assert.equal(northland.next, '');
  assert.equal(northland.status, 'unscheduled');

  const withOpenTask = pipelineWork({
    next_follow_up: '2025-12-11',
    manual_last_contact_at: '2026-12-15T12:00:00Z',
    pipeline_tasks: [{ due_at: '2026-12-16' }],
  }, {}, '2026-12-17');
  assert.equal(withOpenTask.next, '2026-12-16');
  assert.equal(withOpenTask.status, 'overdue');
  assert.equal(withOpenTask.tasks.length, 1);
});

test('filters and sorts the entire stage ahead of pagination, including missing contacts', () => {
  const rows = Array.from({ length: 301 }, (_, index) => ({
    name: 'Company '+String(index).padStart(3,'0'), stage: 'Contacted',
    record: { id: String(index), industry: 'Food & Beverage' }, data: {},
    contacts: index===300 ? [{ name: 'Jordan', email: 'jordan@example.com' }] : [],
  }));
  const filters = { query: '', industry: 'Food & Beverage', stage: 'Contacted', source: '' };
  const sorted = rows.filter(item=>pipelineMatches(item,filters)).sort((a,b)=>comparePipelineRows(a,b,'name',-1));
  assert.equal(paginatePipeline(sorted,1,10).items[0].name, 'Company 300');
  assert.equal(paginatePipeline(sorted,100,25).first, 301);
  assert.equal(paginatePipeline(sorted,7,50).last, 301);
  assert.equal(paginatePipeline([],4,10).first, 0);
  assert.equal(rows.filter(item=>pipelineMatches(item,{...filters,query:'jordan@example.com'})).length, 1);
  assert.equal(rows.filter(item=>pipelineMatches(item,{...filters,stage:'Closed'})).length, 0);
});

test('synced Gmail recipients fill the contact gap and remain distinct from saved contacts', () => {
  const record = { gmail_last_sent_recipients: JSON.stringify({
    from: 'alias@10ktakesmn.com',
    to: JSON.stringify(['PARTNERSHIPS@10ktakesmn.com', 'Alias@10ktakesmn.com', 'sponsorships@example.com']),
  }) };
  const work = pipelineWork(record, {}, today);
  assert.equal(work.outreachRecipient, 'sponsorships@example.com');
  assert.equal(work.contacts.length, 0);
  assert.equal(pipelineMatches({ name: 'Company', ...work }, { query: 'sponsorships@example.com' }), true);
  assert.equal(pipelineWork({ ...record, pipeline_contacts: [{ name: 'Saved Contact' }] }, {}, today).outreachRecipient, '');
  assert.equal(pipelineWork(record, { primary_contact: 'Legacy Contact' }, today).outreachRecipient, '');
  assert.equal(pipelineWork({ gmail_last_sent_recipients: 'invalid' }, {}, today).outreachRecipient, '');
});
