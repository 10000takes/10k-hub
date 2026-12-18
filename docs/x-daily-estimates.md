# X daily partial estimates

`collect_x_daily_estimates.py` samples public counters on up to 100 recent original posts by @10K_Takes. It uses the existing `X_BEARER_TOKEN` and makes one account lookup plus one capped post-list request per enabled run. It does not use the unavailable `/2/tweets/analytics` endpoint.

The first run writes `x_post_snapshots.csv` as a baseline. Each subsequent Central-date run compares the current sample with the previous sample and writes one row to `x_daily_estimates.csv`. An overlapping post contributes only a nonnegative counter change. A new post contributes its counters only if its creation time is after the previous capture. Older first-seen posts are excluded. Missing posts, absent impression counts, and counter decreases are noted separately. Re-running on the same Central date skips all API calls.

The estimates cover the **interval between captures**, not midnight-to-midnight days. The 100-post cap, deleted posts, late activity on older posts, missing public counters, and missed runs can undercount. Do not backfill earlier dates from lifetime or rolling seven-day totals. The Monthly Performance dashboard shows these estimates in their own table and never adds them to its headline views, impressions, engagements, or CSV export.

## Activation

1. Confirm that the X developer app behind `X_BEARER_TOKEN` is attached to a Project and that its read endpoint works. Confirm a credit balance and set a spending limit in the X Developer Console. The scheduled collector adds one capped post read each day; X may charge for it.
2. Deploy the code to `main`. In GitHub, open **Settings → Secrets and variables → Actions → Variables**. Create repository variable `X_DAILY_ESTIMATES_ENABLED` with value `true`. Leave it absent or set it to `false` to keep collection off.
3. Run **Actions → Collect X followers daily → Run workflow** once. Confirm its `Collect capped X post-counter estimates` step succeeds and `x_post_snapshots.csv` contains the baseline. The dashboard correctly shows no estimates yet.
4. After the next Central-date run, confirm `x_daily_estimates.csv` has one dated interval and Monthly Performance shows it under **X post activity estimates**. Check the coverage notes before using the numbers.

Turning the repository variable off stops new post-counter reads by this collector. Existing estimates remain visible. Daily follower counts for all six X accounts continue; the weekly rolling X metrics job is separate.
