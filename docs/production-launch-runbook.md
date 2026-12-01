# 10K Hub Production Launch Runbook

**Status:** Production-readiness review in progress (2026-12-01). No Production writes, migrations, or deployments were performed during this review. The user’s decisions are to keep Production Gmail connected and use separate Google OAuth clients for staging and Production. Production already has CRM/Gmail migrations through `0007`, a connected Gmail credential, and Google OAuth/Gmail Worker secrets recorded in deployment history. Do not follow the original migration steps below without reconciling this live state.

## Verified Production snapshot (read-only)

Checked against Production D1 database `3823f4a6-0ba4-449b-81a5-5fb6a9225b3d` on 2026-12-01:

| Check | Observed |
| --- | --- |
| `sales_records` | 27 clients, 1 lead, 10 prospects (38 total) |
| `sales_activities` | 28 |
| `outreach_log` | 0 |
| Lead stage | `Contacted` in both `stage` and `data_json` |
| Migration ledger | `0002` through `0007` recorded; Wrangler says no migrations pending |
| CRM tables | Companies, contacts, communications, follow-up tasks, Gmail credentials, and Gmail sync queue exist |
| Companies / contacts / communications | 38 / 15 / 56 |
| Gmail OAuth credential rows / sync queue rows | 1 / 0 |
| Production Gmail status | `connected`; initial sync complete; no credential or sync error |
| Latest Production Gmail attempt / success | `2026-12-01T19:15:31.719Z` / `2026-12-01T19:15:33.341Z` |
| Monthly deliverable plans | 1 |
| Active Production Worker version | `0f552bcd-91cd-4eda-a471-0e3a39a66abe` (100% traffic), version 25, created `2026-12-01T01:49:29Z` |

Every D1 query reported `rows_written: 0` and `changed_db: false`. Cloudflare's active-version metadata confirms Production bindings for `DB`, Production `OAUTH_KV`, the Production MCP variables, and secret names including `MCP_AUTH_PASSWORD`, `MCP_CRM_API_TOKEN`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GMAIL_TOKEN_ENCRYPTION_KEY`, and the legacy sales tokens. Secret values were not retrieved. A direct D1 status read (no token refresh) confirmed the Production Gmail mailbox is connected, initial sync is complete, and the last attempt/success had no reported error.

## Stop conditions

Stop immediately if a production schema, migration-ledger entry, CRM count, Worker version, or configuration differs from the audited state. Do not repair a mismatch during the rollout window; capture it and re-audit first. Stop if any command reports an unexpected migration, any backup verification fails, or the OAuth environment is not clearly `production`.

## 1. Pin and validate the release

The previous candidate was commit `6cdc427` on `codex/prod-release-candidate`. It is an ancestor of current `main` (`bffd716`), but it is no longer the full current Worker source. Current `main` includes later Worker changes through `bffd716`, including Gmail draft recording and verification, a Gmail connection diagnostic, retryable draft-write idempotency behavior, and monthly deliverable migration `0007`.

Cloudflare confirms version `0f552bcd-91cd-4eda-a471-0e3a39a66abe` is active at 100% traffic. Its metadata has no Git SHA; it says source `wrangler` and trigger `version_upload`. It includes the old duplicate D1 alias `_10k_takes_sales_command_center` as well as `DB`, both pointing to Production D1. The alias was removed from current `main` and application code does not use it.

Commit chronology and the deployed alias configuration point to a likely repository baseline around `8efb4fd`: that Worker commit predates this version, while the later Gmail draft action commit `5ec948a` postdates it. This is still an inference because the uploaded version has no source commit attached. The Worker diff from `8efb4fd` to current `main` changes `src/gmail.ts`, `src/index.ts`, `src/mcp.ts`, the OpenAPI action file, and `wrangler.jsonc`. Do not deploy until the target commit is selected and the source gap is accepted.

From `workers/sales-command-center`:

```sh
npm test
python3 -m unittest discover -s scripts -p 'test*.py' -v
npx wrangler deploy --dry-run --env=""
```

The Production dry run completed on current `main` and showed Production MCP variables and OAuth KV ID `0aba0c53dcc443b7975c9086b09fe78a`. Root `DB` is configured with the Production D1 ID above; the dry-run output displays its local preview database name. The dedicated staging client ID `328529685065-hutt461qk0tad9np4hu1ci5iinu8o5fg.apps.googleusercontent.com` is set only in `env.staging.vars`. Wrangler’s secret-only update created staging version 28 while preserving the previously deployed client ID; a subsequent config deployment created version 29, which is active at 100% and contains the new ID and staging D1/KV bindings. Production OAuth settings remain unchanged. Tests have not been run as part of this review.

## 2. Create an encrypted local backup destination

The encryption state of `/Volumes/Jack's Passport` could not be verified. Do not store an export there in plaintext. In Disk Utility, choose **File → New Image → Blank Image**. Save it on the private Mac or external volume; name it `10K Hub Production Backup`; select **APFS**, **AES-256 encryption**, **read/write** or **sparse bundle**, and a suitable maximum size. Use a unique password saved in the password manager, not in the repository or shell history. Keep the image mounted only while using it and eject it when finished. Apple documents these options in [Create a secure disk image](https://support.apple.com/en-euro/guide/disk-utility/dskutl11888/mac).

After mounting it as `/Volumes/10K Hub Production Backup`, use that mounted encrypted volume for both SQL files and the restore-check database. Never place either in the repository, GitHub Pages, an unencrypted shared folder, or a ticket/chat. Set private file permissions in the terminal session:

```sh
umask 077
```

## 3. Recheck production before the first change

```sh
cd /Users/jackleverentz/Documents/GitHub/10k-takes-data/workers/sales-command-center
npx wrangler d1 migrations list 10k-takes-sales-command-center --remote
npx wrangler d1 execute 10k-takes-sales-command-center --remote --command "SELECT entity_type,COUNT(*) AS n FROM sales_records GROUP BY entity_type ORDER BY entity_type; SELECT COUNT(*) AS n FROM sales_activities; SELECT COUNT(*) AS n FROM outreach_log; SELECT id,stage,json_extract(data_json,'$.stage') AS json_stage FROM sales_records WHERE entity_type='lead'; SELECT name FROM sqlite_master WHERE type='table' AND name IN ('sales_companies','sales_contacts','sales_communications','sales_follow_up_tasks','sales_gmail_oauth_credentials','sales_gmail_sync_queue','deliverable_monthly_plans','deliverable_monthly_plan_items') ORDER BY name; SELECT name FROM d1_migrations ORDER BY name; SELECT (SELECT COUNT(*) FROM sales_companies) AS companies,(SELECT COUNT(*) FROM sales_contacts) AS contacts,(SELECT COUNT(*) FROM sales_communications) AS communications,(SELECT COUNT(*) FROM sales_gmail_oauth_credentials) AS gmail_oauth_credentials,(SELECT COUNT(*) FROM sales_gmail_sync_queue) AS gmail_sync_queue,(SELECT COUNT(*) FROM deliverable_monthly_plans) AS monthly_deliverable_plans;"
```

Observed baseline: 27 clients, one lead, 10 prospects; 28 activities; no outreach rows; lead stage `Contacted` in both locations; 0005–0007 tables and migration records present. These values replace the old expectations. Re-run the query immediately before any future Production write and stop if the state changes unexpectedly.

## 4. Capture the recovery point and encrypted export

Do this immediately before the first future Production write:

```sh
npx wrangler d1 time-travel info 10k-takes-sales-command-center
npx wrangler d1 export 10k-takes-sales-command-center --remote --output="/Volumes/10K Hub Production Backup/10k-hub-production-prelaunch.sql"
npx wrangler d1 export 10k-takes-sales-command-center --remote --table sales_records --table sales_activities --table outreach_log --table revenue_entries --table deliverable_definitions --table deliverable_monthly --table deliverable_monthly_plans --table deliverable_monthly_plan_items --table sales_users --table sales_discovery_sources --table sales_agent_settings --table sales_research_sources --table sales_record_relationships --table sales_audit_log --table sales_suppressions --table outreach_send_guards --table sales_agent_runs --output="/Volumes/10K Hub Production Backup/legacy-tables-before.sql"
test -s "/Volumes/10K Hub Production Backup/10k-hub-production-prelaunch.sql"
shasum -a 256 "/Volumes/10K Hub Production Backup/10k-hub-production-prelaunch.sql" > "/Volumes/10K Hub Production Backup/10k-hub-production-prelaunch.sha256"
```

Record the fresh Time Travel bookmark in a text file inside the mounted encrypted volume. Verify the export is usable there, not in `/tmp` or the repository:

```sh
sqlite3 "/Volumes/10K Hub Production Backup/restore-check.db" < "/Volumes/10K Hub Production Backup/10k-hub-production-prelaunch.sql"
sqlite3 "/Volumes/10K Hub Production Backup/restore-check.db" "PRAGMA integrity_check; SELECT entity_type,COUNT(*) FROM sales_records GROUP BY entity_type ORDER BY entity_type;"
```

Expected integrity result: `ok`; restored counts should match the current snapshot in the table above. Preserve the export, checksum, and bookmark in the encrypted volume; eject it after use.

## 5. Resolve readiness questions before planning any Production change

The original steps to reconcile the migration ledger, apply migrations `0005`/`0006`, create a new Production KV namespace, and configure a disconnected Gmail state are superseded by the verified live Production snapshot. **Do not run those old commands.** The current config already has a Production-only `OAUTH_KV` ID and the expected Production MCP variables; the staging namespace remains separate.

Before proposing a release:

1. Establish which source commit produced Worker version `0f552bcd-91cd-4eda-a471-0e3a39a66abe`. The deployment list says `Source: Unknown`; the version metadata identifies Wrangler as the upload source but contains no Git SHA. The timestamp-based association with `8efb4fd` is only a hypothesis.
2. Choose the exact intended release commit. Review the Worker-only diff from the verified deployed source through that commit, including `record_gmail_draft`, the Gmail diagnostic, retry/idempotency behavior, `0007`, and the config changes.
3. Preserve the confirmed Production Gmail connection. Do not reconnect, disconnect, or alter Production OAuth secrets as part of readiness. Its direct D1 status reported `connected`, initial sync complete, and no error at the last read-only check.
4. Confirm the new staging OAuth client has the staging callback URI `https://10k-takes-sales-command-center-staging.10ktakes.workers.dev/v1/sales/gmail/callback` saved in Google Cloud Console. Its client ID is set in `env.staging.vars.GOOGLE_OAUTH_CLIENT_ID`; the matching client secret is set only as the staging Worker secret. Version `bbb08f5c-d1ef-4982-a0ad-92d73ffacd24` is active at 100% and Cloudflare confirms the new ID, staging redirect URI, D1, and KV bindings. The existing root Production client ID and secret remain unchanged.
5. The staging mailbox still needs to be reauthorized with the new staging client, since its existing refresh token was issued for the shared client. Do this through the staging Partnerships screen only. After staging reconnect and sync are verified, remove the staging callback URI from the Production OAuth client if it is still listed there.
6. After the release commit is chosen, run the release’s applicable tests and staging smoke checks. No tests were run during this review.
7. Create and verify the encrypted backup in Step 4 before any future Production write.

After these items are resolved, write a new launch sequence from the verified live baseline. Production migration, credential changes, deployment, or synthetic writes require separate explicit approval. Keep this review read-only.

## Rollback

- **Worker rollback:** use only after a separately approved deployment, for bad routing, auth, MCP, or dashboard/API behavior when database integrity and data are intact. Recheck the current pre-release Worker version before using `npx wrangler rollback <VERSION_ID> --name 10k-takes-sales-command-center --env=""`. The old Worker may not serve newer CRM endpoints; additive tables remain intact.
- **Database restore:** use only if verification shows corruption or unintended data mutation that cannot be corrected safely with forward repair. First preserve the post-change state, then restore the fresh pre-change bookmark with `npx wrangler d1 time-travel restore 10k-takes-sales-command-center --bookmark=<FRESH_PRECHANGE_BOOKMARK>`. This overwrites the database and can erase legitimate writes made since the bookmark. Cloudflare documents the destructive restore and recovery bookmark behavior in [D1 Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/).
