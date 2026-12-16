import test, { before, after, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const here = resolve(new URL('.', import.meta.url).pathname, '..');
let compiledDir, worker, gmail, db, env, originalFetch;

before(() => {
  compiledDir = mkdtempSync(join(tmpdir(), '10k-gmail-worker-'));
  execFileSync(join(here, 'node_modules/.bin/tsc'), [
    'src/index.ts', '--target', 'ES2022', '--module', 'commonjs', '--lib', 'ES2022,DOM', '--skipLibCheck', '--outDir', compiledDir,
  ], { cwd: here, stdio: 'pipe' });
  worker = createRequire(import.meta.url)(join(compiledDir, 'index.js')).default;
  gmail = createRequire(import.meta.url)(join(compiledDir, 'gmail.js'));
});
after(() => { if (compiledDir) rmSync(compiledDir, { recursive: true, force: true }); });

class LocalD1 {
  constructor(database) { this.database = database; }
  prepare(sql) {
    const database = this.database;
    return {
      args: [],
      bind(...args) { this.args = args; return this; },
      all() { return { results: database.prepare(sql).all(...this.args) }; },
      run() { return database.prepare(sql).run(...this.args); },
    };
  }
}

beforeEach(() => {
  originalFetch = globalThis.fetch;
  db = new DatabaseSync(':memory:');
  db.exec(readFileSync(join(here, 'schema.sql'), 'utf8'));
  for (const migration of ['0002_partnerships_features.sql', '0003_sales_foundation.sql', '0004_simplify_sales_stages.sql']) {
    db.exec(readFileSync(join(here, 'migrations', migration), 'utf8'));
  }
  const now = new Date().toISOString();
  db.prepare(`INSERT INTO sales_records (id,entity_type,name,stage,industry,status,monthly_revenue,total_value,probability,next_follow_up,contract_end,last_contact,data_json,created_at,updated_at)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`).run('lead', 'lead', 'Northland Ford', 'Contacted', 'Automotive', 'open', 0, 5000, 20, null, null, null,
      JSON.stringify({ primary_contact: 'Jorgen Karlsrud', contact_email: 'jorgen.karlsrud@example.com' }), now, now);
  for (const migration of ['0005_crm_integration_foundation.sql', '0006_gmail_internal_metadata_sync.sql', '0007_monthly_deliverable_plans.sql', '0008_gmail_follow_up_drafts.sql', '0009_in_discussion_pipeline.sql', '0010_gmail_delivery_failures.sql']) {
    db.exec(readFileSync(join(here, 'migrations', migration), 'utf8'));
  }
  env = {
    DB: new LocalD1(db),
    SALES_JACK_TOKEN: 'jack-test-token-with-at-least-thirty-two-characters',
    SALES_CODY_TOKEN: 'cody-test-token-with-at-least-thirty-two-characters',
    PUBLIC_READ_ORIGIN: 'https://10000takes.github.io',
    GOOGLE_OAUTH_CLIENT_ID: 'test-client-id.apps.googleusercontent.com',
    GOOGLE_OAUTH_CLIENT_SECRET: 'test-client-secret',
    GOOGLE_OAUTH_REDIRECT_URI: 'https://worker.test/v1/sales/gmail/callback',
    GMAIL_TOKEN_ENCRYPTION_KEY: Buffer.alloc(32, 7).toString('base64url'),
  };
});
afterEach(() => { globalThis.fetch = originalFetch; db?.close(); });

async function request(path, { method = 'GET', token = env.SALES_JACK_TOKEN, origin = 'https://10000takes.github.io' } = {}) {
  const headers = { Authorization: `Bearer ${token}`, Origin: origin };
  return worker.fetch(new Request(`https://worker.test${path}`, { method, headers }), env);
}

async function connectMailbox() {
  const connectResponse = await request('/v1/sales/gmail/connect', { method: 'POST' });
  assert.equal(connectResponse.status, 200);
  const connect = await connectResponse.json();
  const authorization = new URL(connect.authorization_url);
  assert.equal(authorization.searchParams.get('scope'), 'https://www.googleapis.com/auth/gmail.metadata');
  assert.equal(authorization.searchParams.get('access_type'), 'offline');
  const state = authorization.searchParams.get('state');
  assert.ok(state && state.length >= 32);
  const stateRow = db.prepare('SELECT state_sha256,pkce_verifier_ciphertext FROM sales_gmail_oauth_states').get();
  assert.notEqual(stateRow.state_sha256, state);
  assert.notEqual(stateRow.pkce_verifier_ciphertext, authorization.searchParams.get('code_challenge'));
  globalThis.fetch = async (input) => {
    const url = String(input);
    if (url === 'https://oauth2.googleapis.com/token') return Response.json({ access_token: 'temporary-access-token', refresh_token: 'stored-refresh-token', scope: 'https://www.googleapis.com/auth/gmail.metadata' });
    if (url === 'https://gmail.googleapis.com/gmail/v1/users/me/profile') return Response.json({ emailAddress: 'partnerships@10ktakesmn.com', historyId: '100' });
    throw new Error(`Unexpected network request in test: ${url}`);
  };
  const callback = await worker.fetch(new Request(`https://worker.test/v1/sales/gmail/callback?code=one-time-code&state=${encodeURIComponent(state)}`), env);
  assert.equal(callback.status, 200);
  assert.equal(db.prepare('SELECT status FROM sales_gmail_oauth_credentials').get().status, 'connected');
  return state;
}

test('Gmail connection uses metadata-only OAuth and verifies the exact mailbox', async () => {
  const forbidden = await request('/v1/sales/gmail/connect', { method: 'POST', token: env.SALES_CODY_TOKEN });
  assert.equal(forbidden.status, 403);
  const state = await connectMailbox();
  const credential = db.prepare('SELECT refresh_token_ciphertext,scopes_json FROM sales_gmail_oauth_credentials').get();
  assert.notEqual(credential.refresh_token_ciphertext, 'stored-refresh-token');
  assert.equal(credential.scopes_json, JSON.stringify(['https://www.googleapis.com/auth/gmail.metadata']));
  const status = await request('/v1/sales/gmail/status');
  assert.equal(status.status, 200);
  const statusBody = await status.json();
  assert.equal(statusBody.mailbox.email, 'partnerships@10ktakesmn.com');
  assert.equal(statusBody.follow_up_drafts.enabled, false);
  const replay = await worker.fetch(new Request(`https://worker.test/v1/sales/gmail/callback?code=one-time-code&state=${encodeURIComponent(state)}`), env);
  assert.equal(replay.status, 400, 'OAuth state is single use');
});

test('follow-up drafting opt-in requests and stores the separate Gmail compose scope', async () => {
  env.GMAIL_FOLLOWUP_DRAFTS_ENABLED = 'true';
  const connect = await request('/v1/sales/gmail/connect', { method: 'POST' });
  assert.equal(connect.status, 200);
  const authorization = new URL((await connect.json()).authorization_url);
  const scopes = authorization.searchParams.get('scope').split(' ');
  assert.deepEqual(scopes, ['https://www.googleapis.com/auth/gmail.metadata', 'https://www.googleapis.com/auth/gmail.compose']);
  const state = authorization.searchParams.get('state');
  globalThis.fetch = async (input) => {
    const url = String(input);
    if (url === 'https://oauth2.googleapis.com/token') return Response.json({
      access_token: 'temporary-access-token', refresh_token: 'stored-refresh-token', scope: scopes.join(' '),
    });
    if (url === 'https://gmail.googleapis.com/gmail/v1/users/me/profile') return Response.json({ emailAddress: 'partnerships@10ktakesmn.com', historyId: '100' });
    throw new Error(`Unexpected request: ${url}`);
  };
  const callback = await worker.fetch(new Request(`https://worker.test/v1/sales/gmail/callback?code=one-time-code&state=${encodeURIComponent(state)}`), env);
  assert.equal(callback.status, 200);
  assert.deepEqual(JSON.parse(db.prepare('SELECT scopes_json FROM sales_gmail_oauth_credentials').get().scopes_json), scopes);
  const status = await request('/v1/sales/gmail/status');
  assert.deepEqual((await status.json()).follow_up_drafts, { enabled: true, start_at: null, authorized: true });
});

test('due unanswered contact-linked send creates one editable draft in the original thread', async () => {
  await connectMailbox();
  env.GMAIL_FOLLOWUP_DRAFTS_ENABLED = 'true';
  env.GMAIL_FOLLOWUP_DRAFTS_START_AT = '2000-01-01';
  db.prepare('UPDATE sales_gmail_oauth_credentials SET scopes_json=?').run(JSON.stringify([
    'https://www.googleapis.com/auth/gmail.metadata', 'https://www.googleapis.com/auth/gmail.compose',
  ]));
  db.prepare("UPDATE sales_gmail_sync_state SET initial_sync_complete=1,status='connected',last_success_at=?").run(new Date().toISOString());
  const companyId = db.prepare("SELECT company_id FROM sales_record_companies WHERE record_id='lead'").get().company_id;
  const contactId = 'legacy:email:jorgen.karlsrud@example.com';
  const sentAt = new Date(Date.now()-7*864e5).toISOString();
  const dueAt = new Date(Date.now()-864e5).toISOString().slice(0,10);
  db.prepare(`INSERT INTO sales_communications (id,provider,gmail_message_id,gmail_thread_id,company_id,record_id,contact_id,direction,from_email,to_emails_json,subject,occurred_at,synced_at,gmail_label_ids_json)
    VALUES ('gmail:sent-followup','gmail','sent-followup','thread-followup',?, 'lead',?,'sent','partnerships@10ktakesmn.com','["jorgen.karlsrud@example.com"]','Partnership idea',?,?,'["SENT"]')`).run(companyId,contactId,sentAt,sentAt);
  db.prepare(`INSERT INTO sales_follow_up_tasks (id,company_id,record_id,contact_id,source_communication_id,title,due_at,generated_by,created_by,created_at,updated_at)
    VALUES ('followup-task',?,'lead',?,'gmail:sent-followup','Follow up',?,'gmail_sync','gmail_sync',?,?)`).run(companyId,contactId,dueAt,sentAt,sentAt);
  let creates = 0, remoteReply = true;
  globalThis.fetch = async (input, init = {}) => {
    const url = new URL(String(input));
    if (url.href === 'https://oauth2.googleapis.com/token') return Response.json({ access_token: 'temporary-access-token' });
    if (url.pathname.endsWith('/messages/sent-followup')) return Response.json({
      id: 'sent-followup', threadId: 'thread-followup', labelIds: ['SENT'],
      payload: { headers: [
        { name: 'From', value: 'partnerships@10ktakesmn.com' },
        { name: 'To', value: 'jorgen.karlsrud@example.com' },
        { name: 'Subject', value: 'Partnership idea' },
        { name: 'Message-ID', value: '<original@example.com>' },
      ] },
    });
    if (url.pathname.endsWith('/threads/thread-followup')) return Response.json({ messages: remoteReply
      ? [{ id: 'sent-followup' }, { id: 'remote-reply' }] : [{ id: 'sent-followup' }] });
    if (url.pathname.endsWith('/drafts')) {
      assert.equal(init.method, 'POST');
      const draft = JSON.parse(init.body);
      assert.equal(draft.message.threadId, 'thread-followup');
      const raw = Buffer.from(draft.message.raw, 'base64url').toString('utf8');
      assert.match(raw, /In-Reply-To: <original@example.com>/);
      assert.match(raw, /To: jorgen.karlsrud@example.com/);
      creates++;
      return Response.json({ id: 'draft-created', message: { id: 'draft-message', threadId: 'thread-followup' } });
    }
    throw new Error(`Unexpected request: ${url}`);
  };
  db.prepare('UPDATE sales_gmail_oauth_credentials SET scopes_json=?').run(JSON.stringify(['https://www.googleapis.com/auth/gmail.metadata']));
  await gmail.scheduledFollowUpDrafts(env);
  assert.equal(creates, 0, 'metadata-only authorization must not create a draft');
  db.prepare('UPDATE sales_gmail_oauth_credentials SET scopes_json=?').run(JSON.stringify([
    'https://www.googleapis.com/auth/gmail.metadata', 'https://www.googleapis.com/auth/gmail.compose',
  ]));
  db.prepare(`INSERT INTO sales_communications (id,provider,gmail_message_id,gmail_thread_id,company_id,record_id,contact_id,direction,from_email,occurred_at,synced_at)
    VALUES ('gmail:reply-followup','gmail','reply-followup','thread-followup',?,'lead',?,'received','jorgen.karlsrud@example.com',?,?)`)
    .run(companyId, contactId, new Date(Date.now()-6*864e5).toISOString(), new Date().toISOString());
  await gmail.scheduledFollowUpDrafts(env);
  assert.equal(creates, 0, 'a later reply must prevent follow-up drafting');
  db.prepare("DELETE FROM sales_communications WHERE id='gmail:reply-followup'").run();
  await gmail.scheduledFollowUpDrafts(env);
  assert.equal(creates, 0, 'a reply present in Gmail but not yet synced must prevent drafting');
  remoteReply = false;
  await gmail.scheduledFollowUpDrafts(env);
  await gmail.scheduledFollowUpDrafts(env);
  assert.equal(creates, 1);
  assert.equal(db.prepare("SELECT status FROM sales_gmail_follow_up_drafts WHERE source_communication_id='gmail:sent-followup'").get().status, 'created');
  assert.equal(db.prepare("SELECT title FROM sales_follow_up_tasks WHERE id='followup-task'").get().title, 'Review Gmail follow-up draft');
});

test('new outreach supersedes older automatic tasks across threads, including out-of-order sync', async () => {
  const companyId = db.prepare("SELECT company_id FROM sales_record_companies WHERE record_id='lead'").get().company_id;
  const sent = (id, threadId, when) => ({
    id, threadId, labelIds: ['SENT'], internalDate: String(Date.parse(when)),
    payload: { headers: [
      { name: 'From', value: 'partnerships@10ktakesmn.com' },
      { name: 'To', value: 'jorgen.karlsrud@example.com' },
      { name: 'Subject', value: 'Partnership follow-up' },
    ] },
  });
  const older = sent('older-outreach', 'old-thread', '2026-12-01T16:00:00Z');
  const newer = sent('newer-outreach', 'new-thread', '2026-12-15T16:00:00Z');
  await gmail.syncOneMessage(env, '', older.id, older);
  const original = db.prepare("SELECT id,status FROM sales_follow_up_tasks WHERE dedupe_key='gmail-followup:older-outreach'").get();
  assert.equal(original.status, 'open');
  const now = new Date().toISOString();
  db.prepare(`INSERT INTO sales_follow_up_tasks
    (id,company_id,record_id,title,due_at,status,generated_by,created_by,created_at,updated_at)
    VALUES ('manual-reminder',?,'lead','Manual reminder','2026-12-04','open','manual','jack',?,?)`)
    .run(companyId, now, now);
  await gmail.syncOneMessage(env, '', newer.id, newer);
  assert.equal(db.prepare('SELECT status FROM sales_follow_up_tasks WHERE id=?').get(original.id).status, 'cancelled');
  assert.equal(db.prepare("SELECT status FROM sales_follow_up_tasks WHERE id='manual-reminder'").get().status, 'open');
  assert.equal(db.prepare("SELECT due_at FROM sales_follow_up_tasks WHERE dedupe_key='gmail-followup:newer-outreach'").get().due_at, '2026-12-21');
  await gmail.syncOneMessage(env, '', older.id, older);
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_follow_up_tasks WHERE status='open' AND generated_by='gmail_sync'").get().n, 1);

  db.prepare("DELETE FROM sales_follow_up_tasks WHERE generated_by='gmail_sync'").run();
  db.prepare("DELETE FROM sales_communications WHERE provider='gmail'").run();
  await gmail.syncOneMessage(env, '', newer.id, newer);
  await gmail.syncOneMessage(env, '', older.id, older);
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_follow_up_tasks WHERE status='open' AND generated_by='gmail_sync'").get().n, 1);
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_follow_up_tasks WHERE dedupe_key='gmail-followup:older-outreach'").get().n, 0);
});

test('sync stores header metadata only, records drafts, deduplicates messages and cancels follow-up on reply', async () => {
  await connectMailbox();
  db.prepare(`UPDATE sales_companies SET website='https://northlandford.com' WHERE id=(SELECT company_id FROM sales_record_companies WHERE record_id='lead')`).run();
  assert.equal(db.prepare("SELECT website FROM sales_companies WHERE id=(SELECT company_id FROM sales_record_companies WHERE record_id='lead')").get().website, 'https://northlandford.com');
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_companies WHERE website<>'' AND lower(website) LIKE '%northlandford.com%'").get().n, 1);
  const contactId = 'legacy:email:jorgen.karlsrud@example.com';
  const outgoing = {
    id: 'sent-1', threadId: 'thread-1', labelIds: ['SENT'], internalDate: String(Date.parse('2026-11-19T16:00:00Z')),
    payload: { headers: [
      { name: 'From', value: 'partnerships@10ktakesmn.com' }, { name: 'To', value: 'Jorgen Karlsrud <jorgen.karlsrud@example.com>' },
      { name: 'Subject', value: 'Partnership idea' }, { name: 'Date', value: 'Thu, 19 Nov 2026 10:00:00 -0600' },
    ] },
  };
  const laterSent = {
    id: 'later-sent', threadId: 'thread-1', labelIds: ['SENT'], internalDate: String(Date.parse('2026-11-21T16:00:00Z')),
    payload: { headers: [
      { name: 'From', value: 'partnerships@10ktakesmn.com' },
      { name: 'To', value: 'jorgen.karlsrud@example.com' },
      { name: 'Subject', value: 'Re: Partnership idea' },
    ] },
  };
  const draft = {
    id: 'draft-1', threadId: 'thread-draft', labelIds: ['DRAFT'], internalDate: String(Date.parse('2026-11-19T16:10:00Z')),
    payload: { headers: [
      { name: 'From', value: 'partnerships@10ktakesmn.com' }, { name: 'To', value: 'Jorgen <jorgen.karlsrud@example.com>' },
      { name: 'Subject', value: 'Unsent draft' },
    ] },
  };
  const unrelated = {
    id: 'unrelated-1', threadId: 'unrelated-thread', labelIds: ['INBOX'], internalDate: String(Date.parse('2026-11-19T16:20:00Z')),
    payload: { headers: [{ name: 'From', value: 'Someone <someone@example.org>' }, { name: 'To', value: 'partnerships@10ktakesmn.com' }, { name: 'Subject', value: 'Unrelated private email' }] },
  };
  const unknownContactKnownCompany = {
    id: 'company-domain-1', threadId: 'company-domain-thread', labelIds: ['INBOX'], internalDate: String(Date.parse('2026-11-19T16:30:00Z')),
    payload: { headers: [{ name: 'From', value: 'New Person <new.person@northlandford.com>' }, { name: 'To', value: 'partnerships@10ktakesmn.com' }, { name: 'Subject', value: 'Known company, new contact' }] },
  };
  let historyPoll = 0, metadataGetCount = 0;
  globalThis.fetch = async function fetchMetadata(input, init = {}) {
    const url = new URL(String(input));
    if (url.href === 'https://oauth2.googleapis.com/token') return Response.json({ access_token: 'temporary-access-token' });
    if (url.href === 'https://www.googleapis.com/batch/gmail/v1') {
      assert.equal(init.method, 'POST');
      const boundary = 'metadata-test-boundary';
      const parts = [];
      for (const [index, path] of [...init.body.matchAll(/^GET (\S+) HTTP\/1\.1\r$/gm)].map(match => match[1]).entries()) {
        const response = await fetchMetadata(new URL(path, 'https://gmail.googleapis.com'));
        parts.push(`--${boundary}\r\nContent-Type: application/http\r\nContent-ID: <response-item-${index}@10ktakesmn.com>\r\n\r\nHTTP/1.1 ${response.status} OK\r\n\r\n${await response.text()}\r\n`);
      }
      assert.ok(parts.length);
      return new Response(parts.join('')+`--${boundary}--\r\n`, { headers: { 'Content-Type': `multipart/mixed; boundary=${boundary}` } });
    }
    if (url.pathname.endsWith('/messages')) {
      assert.equal(url.searchParams.has('q'), false, 'metadata scope must not use Gmail search queries');
      return Response.json({ messages: [{ id: 'sent-1' }, { id: 'draft-1' }, { id: 'unrelated-1' }, { id: 'company-domain-1' }] });
    }
    if (url.pathname.endsWith('/messages/sent-1') || url.pathname.endsWith('/messages/draft-1')) {
      assert.equal(url.searchParams.get('format'), 'metadata');
      assert.deepEqual(url.searchParams.getAll('metadataHeaders'), ['From', 'To', 'Cc', 'Subject', 'Date', 'Message-ID', 'In-Reply-To', 'References', 'Auto-Submitted', 'X-Failed-Recipients', 'Content-Type']);
      metadataGetCount++;
      return Response.json(url.pathname.endsWith('/sent-1') ? outgoing : draft);
    }
    if (url.pathname.endsWith('/messages/unrelated-1')) {
      assert.equal(url.searchParams.get('format'), 'metadata');
      return Response.json(unrelated);
    }
    if (url.pathname.endsWith('/messages/company-domain-1')) {
      assert.equal(url.searchParams.get('format'), 'metadata');
      return Response.json(unknownContactKnownCompany);
    }
    if (url.pathname.endsWith('/messages/later-sent')) {
      metadataGetCount++;
      return Response.json(laterSent);
    }
    if (url.pathname.endsWith('/history')) {
      historyPoll++;
      if (historyPoll === 1) return Response.json({ historyId: '101', history: [{ messagesAdded: [{ message: { id: 'sent-1', threadId: 'thread-1' } }, { message: { id: 'reply-1', threadId: 'thread-1' } }] }] });
      if (historyPoll === 2) return Response.json({ historyId: '102', history: [{ messagesAdded: [{ message: { id: 'later-sent', threadId: 'thread-1' } }] }] });
      return Response.json({ historyId: '101', history: [] });
    }
    if (url.pathname.endsWith('/messages/reply-1')) {
      assert.equal(url.searchParams.get('format'), 'metadata');
      return Response.json({
        id: 'reply-1', threadId: 'thread-1', labelIds: ['INBOX'], internalDate: String(Date.parse('2026-11-20T16:00:00Z')),
        payload: { headers: [{ name: 'From', value: 'Jorgen Karlsrud <jorgen.karlsrud@example.com>' }, { name: 'To', value: 'partnerships@10ktakesmn.com' }, { name: 'Subject', value: 'Re: Partnership idea' }] },
      });
    }
    throw new Error(`Unexpected network request in test: ${init.method ?? 'GET'} ${url}`);
  };

  const first = await request('/v1/sales/gmail/sync', { method: 'POST' });
  assert.equal(first.status, 200, await first.clone().text());
  const syncCounts = await first.clone().json();
  assert.equal(syncCounts.unmatched, 1, JSON.stringify(syncCounts));
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_communications WHERE provider='gmail'").get().n, 3);
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_communications WHERE gmail_message_id='unrelated-1'").get().n, 0, 'unmatched messages are discarded');
  const domainMatched = db.prepare("SELECT company_id,contact_id FROM sales_communications WHERE gmail_message_id='company-domain-1'").get();
  assert.ok(domainMatched.company_id, 'unknown contact is retained at company level when the sender domain matches a known company website');
  assert.equal(domainMatched.contact_id, null, 'sync does not invent a contact');
  assert.equal(db.prepare("SELECT direction FROM sales_communications WHERE gmail_message_id='sent-1'").get().direction, 'sent');
  assert.equal(db.prepare("SELECT direction FROM sales_communications WHERE gmail_message_id='draft-1'").get().direction, 'draft');
  assert.equal(db.prepare("SELECT body_ciphertext,snippet FROM sales_communications WHERE gmail_message_id='sent-1'").get().body_ciphertext, '');
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_follow_up_tasks WHERE status='open'").get().n, 1);
  const task = db.prepare("SELECT due_at,contact_id FROM sales_follow_up_tasks WHERE status='open'").get();
  assert.equal(task.due_at, '2026-11-25');
  assert.equal(task.contact_id, contactId);

  const second = await request('/v1/sales/gmail/sync', { method: 'POST' });
  assert.equal(second.status, 200, await second.clone().text());
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_communications WHERE provider='gmail'").get().n, 4);
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_follow_up_tasks WHERE status='open'").get().n, 0);
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_follow_up_tasks WHERE status='cancelled'").get().n, 1);
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_communications WHERE gmail_message_id='reply-1' AND contact_id=?").get(contactId).n, 1);
  assert.equal(db.prepare("SELECT stage FROM sales_records WHERE id='lead'").get().stage, 'In Discussion');
  assert.equal(JSON.parse(db.prepare("SELECT data_json FROM sales_records WHERE id='lead'").get().data_json).stage, 'In Discussion');
  assert.equal(metadataGetCount, 3);
  const timelineResponse = await request('/v1/sales/gmail/communications?record_id=lead');
  const timeline = await timelineResponse.json();
  assert.equal(timelineResponse.status, 200);
  assert.ok(timeline.last_contacted_at);
  assert.ok(timeline.last_reply_at);
  assert.equal(timeline.next_follow_up_at, null);
  const third = await request('/v1/sales/gmail/sync', { method: 'POST' });
  assert.equal(third.status, 200, await third.clone().text());
  assert.equal(db.prepare("SELECT stage FROM sales_records WHERE id='lead'").get().stage, 'In Discussion');
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_follow_up_tasks WHERE status='open'").get().n, 0,
    'a later sent message must not restart generic prospecting follow-ups after a reply');
  assert.equal(metadataGetCount, 4);
});

test('a reply from a new employee promotes a prospect even when the reply syncs before the sent message', async () => {
  await connectMailbox();
  const stamp = new Date().toISOString();
  db.prepare(`INSERT INTO sales_companies (id,name,normalized_name,website,industry,created_at,updated_at)
    VALUES ('new-company','New Brand','new brand','https://newbrand.example','Food',?,?)`).run(stamp, stamp);
  db.prepare(`INSERT INTO sales_records (id,entity_type,name,stage,industry,status,data_json,created_at,updated_at)
    VALUES ('new-prospect','prospect','New Brand','','Food','open','{"source_name":"Research"}',?,?)`).run(stamp, stamp);
  db.prepare(`INSERT INTO sales_record_companies (record_id,company_id,created_at)
    VALUES ('new-prospect','new-company',?)`).run(stamp);
  db.prepare(`INSERT INTO sales_contacts (id,display_name,created_at,updated_at)
    VALUES ('original-contact','Original Recipient',?,?)`).run(stamp, stamp);
  db.prepare(`INSERT INTO sales_contact_emails (id,contact_id,email,normalized_email,created_at)
    VALUES ('original-email','original-contact','original@newbrand.example','original@newbrand.example',?)`).run(stamp);
  db.prepare(`INSERT INTO sales_company_contacts (company_id,contact_id,created_at)
    VALUES ('new-company','original-contact',?)`).run(stamp);
  const messages = {
    'a-reply': { id: 'a-reply', threadId: 'new-thread', labelIds: ['INBOX'], internalDate: String(Date.parse('2026-12-08T16:00:00Z')),
      payload: { headers: [{ name: 'From', value: 'new.person@newbrand.example' }, { name: 'To', value: 'partnerships@10ktakesmn.com' }] } },
    'z-sent': { id: 'z-sent', threadId: 'new-thread', labelIds: ['SENT'], internalDate: String(Date.parse('2026-12-07T16:00:00Z')),
      payload: { headers: [{ name: 'From', value: 'partnerships@10ktakesmn.com' }, { name: 'To', value: 'original@newbrand.example' }] } },
  };
  globalThis.fetch = async function fetchMetadata(input, init = {}) {
    const url = new URL(String(input));
    if (url.href === 'https://oauth2.googleapis.com/token') return Response.json({ access_token: 'temporary-access-token' });
    if (url.href === 'https://www.googleapis.com/batch/gmail/v1') {
      const boundary = 'reply-before-send-boundary', parts = [];
      for (const [index, path] of [...init.body.matchAll(/^GET (\S+) HTTP\/1\.1\r$/gm)].map(match => match[1]).entries()) {
        const response = await fetchMetadata(new URL(path, 'https://gmail.googleapis.com'));
        parts.push(`--${boundary}\r\nContent-Type: application/http\r\nContent-ID: <response-item-${index}@10ktakesmn.com>\r\n\r\nHTTP/1.1 ${response.status} OK\r\n\r\n${await response.text()}\r\n`);
      }
      return new Response(parts.join('')+`--${boundary}--\r\n`, { headers: { 'Content-Type': `multipart/mixed; boundary=${boundary}` } });
    }
    if (url.pathname.endsWith('/messages')) return Response.json({ messages: [{ id: 'a-reply' }, { id: 'z-sent' }] });
    const id = url.pathname.split('/').pop();
    if (messages[id]) return Response.json(messages[id]);
    throw new Error(`Unexpected request: ${url}`);
  };
  const result = await request('/v1/sales/gmail/sync', { method: 'POST' });
  assert.equal(result.status, 200, await result.clone().text());
  const lead = db.prepare("SELECT id,stage,data_json FROM sales_records WHERE entity_type='lead' AND name='New Brand'").get();
  assert.equal(lead.id, 'reply-lead:new-prospect');
  assert.equal(lead.stage, 'In Discussion');
  assert.equal(JSON.parse(lead.data_json).source_name, 'Research');
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_follow_up_tasks WHERE company_id='new-company' AND status='open'").get().n, 0);
});

test('delivery failure stays a notice, creates one address-correction task, and does not promote the prospect', async () => {
  await connectMailbox();
  const now = new Date().toISOString();
  db.prepare(`INSERT INTO sales_companies (id,name,normalized_name,website,industry,created_at,updated_at)
    VALUES ('bounce-company','Jostens','jostens','https://jostens.example','Retail',?,?)`).run(now,now);
  db.prepare(`INSERT INTO sales_records (id,entity_type,name,stage,industry,status,data_json,created_at,updated_at)
    VALUES ('bounce-prospect','prospect','Jostens','','Retail','open','{}',?,?)`).run(now,now);
  db.prepare(`INSERT INTO sales_record_companies (record_id,company_id,created_at)
    VALUES ('bounce-prospect','bounce-company',?)`).run(now);
  const messages = {
    'a-sent': { id:'a-sent',threadId:'bounce-thread',labelIds:['SENT'],internalDate:String(Date.parse('2026-12-03T21:17:00Z')),
      payload:{headers:[{name:'From',value:'partnerships@10ktakesmn.com'},{name:'To',value:'amanda@jostens.example'},{name:'Subject',value:'Partnership opportunities'}]} },
    'b-bounce': { id:'b-bounce',threadId:'bounce-thread',labelIds:['INBOX'],internalDate:String(Date.parse('2026-12-03T21:18:00Z')),
      payload:{headers:[{name:'From',value:'postmaster@jostens.example'},{name:'To',value:'partnerships@10ktakesmn.com'},{name:'Subject',value:'Undeliverable: Partnership opportunities'},{name:'Auto-Submitted',value:'auto-generated'}]} },
  };
  globalThis.fetch = async function fetchMetadata(input, init={}) {
    const url=new URL(String(input));
    if (url.href==='https://oauth2.googleapis.com/token') return Response.json({access_token:'temporary-access-token'});
    if (url.href==='https://www.googleapis.com/batch/gmail/v1') {
      const boundary='bounce-test-boundary',parts=[];
      for (const [index,path] of [...init.body.matchAll(/^GET (\S+) HTTP\/1\.1\r$/gm)].map(match=>match[1]).entries()) {
        const response=await fetchMetadata(new URL(path,'https://gmail.googleapis.com'));
        parts.push(`--${boundary}\r\nContent-Type: application/http\r\nContent-ID: <response-item-${index}@10ktakesmn.com>\r\n\r\nHTTP/1.1 ${response.status} OK\r\n\r\n${await response.text()}\r\n`);
      }
      return new Response(parts.join('')+`--${boundary}--\r\n`,{headers:{'Content-Type':`multipart/mixed; boundary=${boundary}`}});
    }
    if (url.pathname.endsWith('/messages')) return Response.json({messages:[{id:'a-sent'},{id:'b-bounce'}]});
    if (url.pathname.endsWith('/history')) return Response.json({historyId:'101',history:[]});
    const id=url.pathname.split('/').pop();
    if (messages[id]) return Response.json(messages[id]);
    throw new Error(`Unexpected request: ${url}`);
  };
  const response=await request('/v1/sales/gmail/sync',{method:'POST'});
  assert.equal(response.status,200,await response.clone().text());
  assert.equal(db.prepare("SELECT message_kind FROM sales_communications WHERE gmail_message_id='b-bounce'").get().message_kind,'delivery_failure');
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_records WHERE entity_type='lead' AND name='Jostens'").get().n,0);
  const task=db.prepare("SELECT task_type,title,status,source_communication_id FROM sales_follow_up_tasks WHERE company_id='bounce-company'").get();
  assert.equal(task.task_type,'delivery_failure');
  assert.equal(task.status,'open');
  assert.equal(task.source_communication_id,'gmail:b-bounce');
  const timeline=await request('/v1/sales/gmail/communications?record_id=bounce-prospect');
  const data=await timeline.json();
  assert.equal(data.last_reply_at,null);
  assert.ok(data.communications.some(item=>item.message_kind==='delivery_failure'));
  const second=await request('/v1/sales/gmail/sync',{method:'POST'});
  assert.equal(second.status,200);
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_follow_up_tasks WHERE company_id='bounce-company'").get().n,1);
});

test('Gmail OAuth callback refuses a different mailbox', async () => {
  const connect = await request('/v1/sales/gmail/connect', { method: 'POST' });
  const state = new URL((await connect.json()).authorization_url).searchParams.get('state');
  globalThis.fetch = async (input) => {
    const url = String(input);
    if (url === 'https://oauth2.googleapis.com/token') return Response.json({ access_token: 'temporary-access-token', refresh_token: 'temporary-refresh-token', scope: 'https://www.googleapis.com/auth/gmail.metadata' });
    if (url === 'https://gmail.googleapis.com/gmail/v1/users/me/profile') return Response.json({ emailAddress: 'someone-else@gmail.com', historyId: '100' });
    if (url === 'https://oauth2.googleapis.com/revoke') return new Response('', { status: 200 });
    throw new Error(`Unexpected request: ${url}`);
  };
  const response = await worker.fetch(new Request(`https://worker.test/v1/sales/gmail/callback?code=one-time-code&state=${encodeURIComponent(state)}`), env);
  assert.equal(response.status, 403);
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM sales_gmail_oauth_credentials').get().n, 0);
});

test('scheduled sync records failures and retries them on the next schedule while credentials remain valid', async () => {
  await connectMailbox();
  let attempts = 0;
  globalThis.fetch = async (input) => {
    const url = new URL(String(input));
    if (url.href === 'https://oauth2.googleapis.com/token') return Response.json({ access_token: 'temporary-access-token' });
    if (url.pathname.endsWith('/messages')) { attempts++; return Response.json({ error: 'temporary failure' }, { status: 503 }); }
    throw new Error(`Unexpected request: ${url}`);
  };
  const runCron = async () => {
    let task;
    await worker.scheduled({}, env, { waitUntil(promise) { task = promise; } });
    await task;
  };
  await runCron();
  assert.equal(db.prepare("SELECT status FROM sales_gmail_sync_state WHERE mailbox_email='partnerships@10ktakesmn.com'").get().status, 'error');
  await runCron();
  assert.equal(attempts, 2, 'the next scheduled run retries a transient failure');
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM sales_audit_log WHERE action='gmail_sync_scheduled_failed'").get().n, 2);
});
