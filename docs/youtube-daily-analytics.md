# YouTube daily analytics for Monthly Performance

The existing `YOUTUBE_API_KEY` can read public subscriber and video counters, but it cannot retrieve channel-owned calendar-day Analytics reports. `collect_youtube_daily_analytics.py` uses a separate, read-only OAuth grant to retrieve `views`, `likes`, `comments`, `subscribersGained`, and `subscribersLost` by day. It stores `views_daily`, `engagements_daily` (likes + comments), and `followers_gained_daily` (subscribers gained − lost) in `metrics.csv`. No email, video, or channel settings are modified.

YouTube defines each reporting day in **Pacific Time**. The 10K Hub's month filter uses Central Time. Monthly YouTube totals are therefore labeled partial because the two month boundaries differ by two hours; they are still actual YouTube Analytics daily counts. Recent days may be absent until YouTube finishes processing them. The collector rechecks the latest 14 reported days on every run and replaces those daily rows by key.

## One-time activation

1. First identify the Google Account that **owns** the `@10K_Takes` channel. In YouTube Studio, open **Settings → Permissions** if you need to check. A delegated Studio user may not be able to use YouTube APIs. In Google Cloud Console, use a project you control and **enable YouTube Analytics API**. On **Google Auth Platform → Audience**, choose an audience that includes the owner account. For a new single-user project created by that account, Google's **Personal** audience is an option. An **Internal** Workspace project works only when the channel-owning account belongs to that same organization. If the account is outside the organization and Personal is unavailable, use **External**; an External app left in Testing has a short-lived refresh token for this scope.
2. On **Google Auth Platform → Data Access**, select **Add or remove scopes** and add only `https://www.googleapis.com/auth/yt-analytics.readonly` for this collector. On **Clients**, create an OAuth client of type **Desktop app** and download its client JSON to a private location **outside this repository**. Do not commit it. Google may offer the Personal audience and Desktop client during a single onboarding flow; confirm that YouTube Analytics API is enabled afterward.
3. On your Mac, from the repository root run `python3 scripts/authorize_youtube_analytics.py /absolute/path/to/your-desktop-client.json`. Sign in with the Google Account that owns `@10K_Takes`, approve the read-only Analytics access, and return to Terminal. The helper saves the refresh token to `~/.config/10k-hub/youtube-analytics-refresh-token` with owner-only permissions. It does not print the token.
4. In the GitHub repository, open **Settings → Secrets and variables → Actions → Secrets**. Add the Desktop client's ID as `YT_ANALYTICS_CLIENT_ID`, its secret as `YT_ANALYTICS_CLIENT_SECRET`, and the contents of the saved token file as `YT_ANALYTICS_REFRESH_TOKEN`. The existing `YOUTUBE_API_KEY` must remain configured. Never paste credentials into an issue, chat, or commit.
5. After these changes are merged to `main`, go to **Settings → Secrets and variables → Actions → Variables** and set `YOUTUBE_ANALYTICS_ENABLED` to `true`. This switch keeps the collector inactive until all credentials are ready.
6. Open **Actions → Collect follower counts → Run workflow** once. Check that **Collect YouTube finalized daily analytics** succeeded. Then inspect `metrics.csv` for `YouTube` rows with `views_daily`, `engagements_daily`, and `followers_gained_daily`. The first successful run requests available history starting January 1, 2026. Subsequent daily runs revisit recent dates automatically.

If the first run returns HTTP 403, confirm the Analytics API is enabled in the OAuth client's Google Cloud project, that the signed-in account owns or manages the exact channel, and that the requested scope was granted. If the token refresh fails, create a new grant and replace only the refresh-token secret. An **External** OAuth app left in **Testing** issues refresh tokens that expire after seven days for this scope; use a suitable durable app configuration before relying on unattended collection.

The collection workflow is scheduled daily for 5:00 AM Central Time. YouTube Analytics may not yet have finalized the previous day at that hour, so the newest available reported day can lag. Missing days are not filled with guessed zeros, and the dashboard does not convert rounded public channel totals or recent-video lifetime counts into daily activity.

## Sources

- [YouTube Analytics channel reports](https://developers.google.com/youtube/analytics/channel_reports)
- [YouTube Analytics reports.query](https://developers.google.com/youtube/analytics/reference/reports/query)
- [YouTube Analytics authorization and scopes](https://developers.google.com/youtube/reporting/guides/authorization)
- [YouTube reporting-day timezone](https://developers.google.com/youtube/analytics/dimensions)
- [Google refresh-token expiration](https://developers.google.com/identity/protocols/oauth2)
- [Google Auth Platform audience and Personal mode](https://support.google.com/cloud/answer/15544987)
