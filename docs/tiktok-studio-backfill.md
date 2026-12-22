# TikTok Studio Overview backfill

While TikTok for Business Accounts API approval is pending, use the owned account's TikTok Studio **Overview** CSV export to backfill dated main-account views and engagements. The original export is not committed to the repository.

Run `python3 scripts/import_tiktok_studio_overview.py "/path/to/Overview.csv" --year 2026` to preview, then add `--apply` to save. The importer requires the exact Overview columns, rejects duplicate dates and malformed counts, and will not overwrite a different value already stored for the same date and metric. Repeat imports of the same file add no rows.

The export omits the year and reporting timezone, so confirm the selected year and date range in TikTok Studio. The values are stored under the dates printed in the export. `Video Views` becomes `views_daily`; `Likes + Comments + Shares` becomes `engagements_daily`. Profile views are not relabeled as impressions. Monthly Performance uses these dated rows and reports partial coverage when days are missing. Once the Accounts API is authorized, its dated values can replace the matching keys through the scheduled collector after comparison against the Studio export.
