# TikTok daily analytics for Monthly Performance

The current TikTok Display API collector saves follower counts and rolling counters for recent videos. Those counters cannot supply a December total for all views or engagements. The intended source is the TikTok for Business **Accounts Insights** API, using the 10K Takes account's own authorization.

## Current status

The existing app shown in TikTok for Developers is a **sandbox Display API app**. TikTok rejected its production application because the stated use was personal or internal. That app and its `TIKTOK_CLIENT_KEY` / `TIKTOK_REFRESH_TOKEN_*` credentials cannot unlock Accounts Insights. Do not submit an inaccurate public-product description to bypass that review. Submission of a separate TikTok for Business Accounts API application has **not been confirmed**. The date-based collector stays disabled until TikTok grants production `user.insights` access and the account owner authorizes `@10ktakes`.

## Access to request

1. Sign in to the [TikTok for Business Developers portal](https://business-api.tiktok.com/portal/) with an account that can manage a developer app. Check **My Apps** for an existing app; use it if it can request TikTok Accounts access. This is separate from the app at developers.tiktok.com that supplies the current Display API tokens.
2. Complete the [Accounts API Access Application Form](https://bytedance.sg.larkoffice.com/share/base/form/shrlgu4WEvtSXpEDLcCw56u4Rfc) before submitting a new app or requesting a TikTok Accounts scope increase. Describe the use case as read-only daily analytics for the owned `@10ktakes` account in the private 10K Hub Monthly Performance dashboard.
3. In the app's **Authorization → Scope of permission**, request **TikTok Accounts** and the minimum `user.insights` permission needed for profile insights. Submit the app or scope change for TikTok review. Do not request publishing or comment-management permissions for this collector.
4. After approval, use the app's **TikTok account holder authorization URL** under **My Apps → App Detail → Basic Information**. Sign in as the owner of `@10ktakes` and grant the approved permission. Keep the app ID, secret, authorization code, access token, refresh token, and account `open_id` out of the repository and chat. The authorization code is short-lived and single-use.

## Data contract for the collector

The [profile insights endpoint](https://business-api.tiktok.com/portal/docs/get-profile-data-of-a-tiktok-account/v1.3) is `GET /open_api/v1.3/business/get/`, authenticated with the Accounts API `Access-Token` and the authorized account's `business_id` (`open_id`). Request dated `video_views`, `likes`, `comments`, and `shares` using `start_date` and `end_date`. Its reporting dates are UTC and its lookback is at most 60 days. The API can lag, so collection must retry recent dates and merge observations by date, account, platform, and metric. Missing or incomplete dates must stay unavailable, never become zero.

For the dashboard, `views_daily` comes from `video_views`. `engagements_daily` is likes + comments + shares. The video view count includes organic and paid views; daily likes may differ from Studio because the API does not subtract unlikes. Confirm the returned dates and sums against a matching **UTC** date range in TikTok Studio before enabling scheduled collection. The existing rolling `views_7d` and `engagements_7d` must not be added to monthly totals.

The separate `collect_tiktok_daily_analytics.py` reads `/business/get/` for the main account, converts each returned UTC day into `views_daily` and `engagements_daily` rows in `metrics.csv`, and re-reads the latest 14 days to incorporate finalized values. It does not turn missing components into zero. GitHub's Collect workflow runs it only when repository variable `TIKTOK_ACCOUNTS_ANALYTICS_ENABLED` is `true`.

The Accounts API access token expires after one day and is renewed through `/tt_user/oauth2/refresh_token/`. The job saves a changed refresh token back to its GitHub Actions secret before reading insights. It requires these separate repository secrets: `TIKTOK_ACCOUNTS_CLIENT_ID`, `TIKTOK_ACCOUNTS_CLIENT_SECRET`, `TIKTOK_ACCOUNTS_REFRESH_TOKEN`, `TIKTOK_ACCOUNTS_BUSINESS_ID` (the authorized `open_id`), and `TIKTOK_ACCOUNTS_SECRET_ROTATION_TOKEN` (a fine-grained token restricted to this repository with Secrets read/write permission). Keep them out of files and chat. The collector will fail closed if any are absent or rotation cannot be saved.

After TikTok approves the **TikTok for Business** application, authorize the main account, exchange the returned code using the Accounts API `/tt_user/oauth2/token/` endpoint, add these secrets, then set the repository variable to `true` and run the Collect action manually. Inspect the TikTok collector step and compare its first daily values against matching UTC dates in TikTok Studio. No live collection has been validated yet because approval is pending. TikTok's documented 60-day lookback means older missing months cannot be recovered through this endpoint.

Sources: [Accounts API overview](https://business-api.tiktok.com/portal/docs/accounts-api-overview/v1.3), [developer app setup](https://business-api.tiktok.com/portal/docs/create-a-developer-app/v1.3), [profile insights](https://business-api.tiktok.com/portal/docs/get-profile-data-of-a-tiktok-account/v1.3), [Accounts API FAQ](https://business-api.tiktok.com/portal/docs/accounts-api-faqs/v1.3).
