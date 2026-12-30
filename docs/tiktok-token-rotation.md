# TikTok OAuth token rotation

The active `collect_tiktok.py` collector uses TikTok for Developers' Display API
for six accounts. Its OAuth token endpoint returns `expires_in` and
`refresh_expires_in`. TikTok for Business Accounts API collection is separate
and uses `expires_in` and `refresh_token_expires_in`.

## Display API production setup

1. The workflows pass the existing `THREADS_SECRET_ROTATION_TOKEN` Actions
   secret to the TikTok collector as `TIKTOK_DISPLAY_SECRET_ROTATION_TOKEN`.
   That repository-scoped credential already has Secrets: Read and write. No
   new GitHub token or secret is needed. The collector checks its access
   before calling TikTok and never prints token values.
2. Deploy the collector and workflow changes promptly; rotation was already
   observed in the December 30 collection run. The
   three active workflows that can refresh the Display API credential share one
   concurrency group so they cannot refresh the same token simultaneously.
3. Run `Collect follower counts` once using `workflow_dispatch`. Check the
   `Collect TikTok followers` step and all six account rows. A successful
   refresh saves each returned refresh token before reading that account's
   metrics. A failed secret update stops that account's collection.
4. If a refresh fails because a saved token was already invalidated or expired,
   reauthorize that account with `tiktok_setup.py`, replace its repository
   Actions secret, and rerun the collector. Never paste tokens in an issue or chat.

The December 30 run reported replacement tokens for State of Skol and
Captain's Patch but did not save them. Their stored tokens may therefore need
reauthorization. Sign in to each correct TikTok account when using
`tiktok_setup.py`, then save its new refresh token as
`TIKTOK_REFRESH_TOKEN_STATE_OF_SKOL` or
`TIKTOK_REFRESH_TOKEN_CAPTAINS_PATCH`, respectively. The helper requests
`video.list` as well as the follower scopes so recent video metrics continue.

The collector checks TikTok's returned access-token lifetime and warns when
the returned refresh-token lifetime is under 30 days. Refresh rotation does
not extend the original authorization's expiry, so account owners must
reauthorize before that date.

## TikTok for Business Accounts API

`collect_tiktok_daily_analytics.py` is conditional on
`TIKTOK_ACCOUNTS_ANALYTICS_ENABLED`. When this integration is approved and
enabled, it already saves every changed `TIKTOK_ACCOUNTS_REFRESH_TOKEN`
through `TIKTOK_ACCOUNTS_SECRET_ROTATION_TOKEN` before requesting insights.
The collector now checks returned `expires_in` and
`refresh_token_expires_in`, and warns with fewer than 30 days remaining.
