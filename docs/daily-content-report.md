# Daily Content Intelligence

The Daily Content Intelligence workflow generates a two-page PDF for the previous calendar day in `America/Chicago`, then delivers it by email at **7:00 AM America/Chicago**. It combines Gemini-powered editorial recommendations with AI-assisted performance analysis, deterministic fallback content, and explicit collection-coverage warnings. The PDF is attached through the existing Resend integration; a manifest-based handoff carries the generated PDF, JSON report, date, and delivery metadata between workflow steps.

## Schedule and data freshness

- The report workflow is scheduled once daily at 7:00 AM Chicago time and runs when GitHub starts it, even if the runner starts late. The separate Content Intelligence snapshot workflow publishes dashboard data. Daily email delivery runs through the PDF report workflow.
- The snapshot workflow first attempts collection at 12:05 AM and has hourly recovery opportunities through 6:05 AM Chicago time. Its gate uses the runner's actual Chicago-local start time, including daylight-saving changes.
- A snapshot's performance date is yesterday, while its `captured_at` and per-platform collection timestamps remain the actual collection times. Late collection is never backdated.
- Before the 7:00 AM report, saved snapshots and collector coverage determine whether performance analysis is available and current. Missing, stale, partial, or failed platform data is disclosed. The report omits unsupported calculations while still delivering useful editorial recommendations.
- Daily counter comparisons require posts present in both captures. A missing day is not filled with zero, estimated from lifetime totals, or reconstructed as a historical snapshot.
- Snapshot files, coverage details, per-post performance observations, attempt markers, reports, and delivery status are stored under `.github/content-report-data/` in Git. Workflow artifacts provide a separate short-term handoff; they are not the persistent historical record.

## Collection recovery and duplicate protection

The snapshot workflow records a date-specific attempt marker before making platform API calls. A delayed scheduled run can collect if no snapshot or prior attempt exists. Once a snapshot is saved—or an attempt begins—the other scheduled recovery runs do not make another collection for that date. The marker records the actual start/completion times and platform status.

If a snapshot is missing after an interrupted or incomplete attempt, inspect the run, attempt marker, and coverage file first. Do not repeatedly rerun the collection. An authorized operator can manually dispatch the workflow; checking **force** deliberately overrides the guard and may repeat provider API requests. The saved data still records its real capture time. A scheduled run that skips writes an explicit `SKIPPED_*` state to its Actions summary; it is not evidence that collection succeeded. A capture with a failed or missing platform result is persisted with its coverage and the workflow ends as failed.

This recovery path reuses the existing collectors and does not add scheduled provider calls: only the first eligible run for the day calls them. Automatic retries after a recorded attempt are suppressed to avoid duplicate calls and rate-limit pressure. If the first attempt fails before saving a snapshot, recovery requires review and an intentional manual dispatch.

## Report contents and measurement limits

- Gemini supplies structured editorial recommendations and performance analysis when the configured secret and model are available. Schema validation, sanitized diagnostics, and deterministic fallback generation remain in place.
- Performance compares tracked post counters across actual snapshots. Coverage depends on the platforms' APIs, feed windows, credentials, and collector limits; it is not a guarantee of complete account-wide analytics.
- Views and X impressions remain separate measures. Missing metrics are unavailable, never silently treated as zero.
- Historical baselines use valid comparisons only; missing or stale captures do not count as zero. Comparisons are omitted until enough valid history exists.
- A snapshot may be partial. Its per-platform coverage state and actual timestamps are carried into the report so the reader can distinguish complete, partial, failed, stale, and missing data.

## Manual workflow modes

In **Actions → Daily Content Report → Run workflow**, choose a mode:

- **Preview** generates the report and artifact without validating a recipient or sending email.
- **Validate** checks the manifest, recipient, sender, and Resend configuration without sending.
- **Send** is an explicit one-time delivery for the selected report date (blank means today in Chicago, reporting yesterday).
- **Resend** is an explicit duplicate send and should be used only after checking whether the earlier message arrived.

Scheduled delivery uses the existing production Resend secrets: `RESEND_API_KEY`, `RESEND_FROM`, and `DAILY_CONTENT_REPORT_TO` (or the existing `OPPORTUNITIES_EMAIL_TO` fallback). Keep all values in GitHub Actions secrets. The filename is `10K-Takes-Daily-Content-Intelligence-YYYY-MM-DD.pdf`, and the subject is `10K Takes Daily Content Intelligence | [Full Report Date]`.

The workflow saves the report before delivery, attaches the PDF through the manifest, records provider status and message ID, and uses a stable idempotency key for the scheduled date. Definite failures are recorded. An uncertain delivery is not automatically resent; check Resend before a manual resend.

## Operating costs and limits

The approved AI operating budget is **$5/month**. One recent production report recorded an estimated Gemini cost of **$0.004851**; at that observed usage, 30 daily reports would be about **$0.15**. Token use and provider pricing can change, so this is an estimate, not a billing guarantee. The workflow makes at most one Gemini request per report run and enforces per-run input/output token bounds. Manual runs can each consume a separate request; those bounds and Cloud billing alerts are **not** a cumulative monthly spending cap.

Platform API usage follows the existing collectors' credentials, pagination caps, quotas, and provider billing. The hourly recovery triggers do not themselves make extra API calls: the date-specific guard allows only one automatic attempt. A manual forced recollection can make additional calls. Check current provider usage and quotas before deliberately forcing a second collection.

## Rollback and recovery

The report and snapshot workflow changes do not require database migrations. To roll back code, revert the release commit that changed the relevant workflow or generator, then restore the prior workflow files through the normal Git review process. Preserve `.github/content-report-data/` during rollback; do not delete immutable snapshots, observations, reports, attempt markers, or delivery status as part of a code rollback.

If collection is unhealthy, first inspect the Actions summary, the dated attempt marker, and the dated coverage JSON. A missing marker means an attempt was not recorded and the next scheduled fallback may collect. A `started` marker without a snapshot means the result is uncertain; review logs and provider usage before any intentional manual retry. A saved partial snapshot is not automatically replaced. The report may continue with a coverage warning while collection is investigated.

For detailed production-release recovery procedures, see [the production launch runbook](production-launch-runbook.md).
