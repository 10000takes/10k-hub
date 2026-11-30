# Daily Content Intelligence: readiness and operating notes

Daily Content Intelligence is active. It produces a two-page PDF for the previous Chicago calendar day, uses Gemini for structured editorial recommendations and AI-assisted performance analysis with a deterministic fallback, and delivers through the existing Resend workflow at 7:00 AM America/Chicago. The PDF and report metadata move between workflow steps through a manifest. Detailed schedule, collection recovery, manual modes, cost, privacy, and rollback instructions are in [daily-content-report.md](daily-content-report.md).

## Data and interpretation limits

- Social coverage depends on each platform's API permissions, feed window, credentials, pagination cap, and metric availability. Incomplete coverage is disclosed; missing counters are never treated as zero.
- Historical comparisons require actual saved observations. The workflow does not fabricate, backdate, or reconstruct missing snapshots.
- Platform activity describes tracked posts, not guaranteed account-wide totals. Views and X impressions are separate measures.
- The report remains useful when performance data is incomplete: unsupported calculations are omitted while editorial recommendations can still be delivered.
- Current snapshot resilience uses local Chicago time, hourly fallback opportunities before the report, and a persistent one-attempt guard to avoid duplicate automatic API pulls. After a recorded failed attempt, inspect its status and provider usage before manually forcing another collection.

## Cost and access

The approved Gemini target is $5/month. The most recent saved production report records estimated Gemini usage of $0.004851; at that observed usage, a 30-report month would be about $0.15. This is variable usage, not a billing guarantee or a hard monthly cap. Per-run request and token limits do not limit cumulative spend from repeated manual runs.

The report is delivered by email and saved with its JSON, PDF, manifest, and delivery status under `.github/content-report-data/`. Repository access should remain limited to authorized staff. Do not move report artifacts into the public dashboard directory.

## Validation status

The test suite verifies report generation, data freshness handling, AI schema and fallback behavior, delivery idempotency, file handoff, and snapshot gating. Production report status and provider message IDs are persisted separately from collection health; a successful email delivery does not imply that every platform snapshot was collected.
