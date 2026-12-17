# Content Intelligence archive

The Content Intelligence workspace is archived as of December 16, 2026. Its code, configuration, stored D1 records, R2 objects, published historical files, and past report artifacts are retained for a possible return.

## Disabled

- The navigation tab is hidden; old `#content-generation` links open Analytics, and the workspace does not activate or request its data.
- The `10k-takes-content-intelligence` Worker returns HTTP 410 for all endpoints when `CONTENT_INTELLIGENCE_ARCHIVED` is `true`. Deploy `workers/content-intelligence` for this setting to take effect in Production.
- The daily Content Intelligence report, live validation, and AI Clip Strategist GitHub Actions workflows are preserved in `.github/archived-workflows/`. GitHub Actions only runs workflow files in `.github/workflows/`. These three workflows were also disabled in GitHub Actions on December 16, 2026.
- The separate `content-intelligence.yml` snapshot workflow remains active pending a review of its relationship to the Friday report. It can still run when `CONTENT_INTELLIGENCE_ENABLED` or `COMPETITOR_INTELLIGENCE_ENABLED` is `true`.

## Kept running

- `collect.yml`, `collect-x.yml`, and `collect-x-main-daily.yml` continue to collect the data used by Analytics and Monthly Performance.
- `daily-content-snapshot.yml` continues to capture post data used by `weekly-analytics-report.yml`.
- The Friday Weekly Analytics Report and Campaign Tracker remain active.

## Restore later

1. Review current API permissions, costs, and credentials before reactivation.
2. Set `CONTENT_INTELLIGENCE_ARCHIVED` to `false` in the Worker configuration and deploy that Worker.
3. Move only the desired workflows from `.github/archived-workflows/` back into `.github/workflows/` and enable them in GitHub Actions.
4. Review `CONTENT_INTELLIGENCE_ENABLED` and `COMPETITOR_INTELLIGENCE_ENABLED` for the snapshot workflow before changing them.
5. Put `content-generation` back in the `SECS` array, remove `hidden` from its navigation button, set `CONTENT_INTELLIGENCE_ARCHIVED=false` in `index.html`, and publish the site.

No stored Content Intelligence data or secrets are deleted by this archive.
