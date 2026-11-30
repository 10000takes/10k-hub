# Daily Content Intelligence report: local preview and rollout notes

## Current architecture

- `.github/workflows/content-intelligence.yml` runs the news opportunity collector and optional competitor collection. The opportunity collector uses Google News RSS plus optional configured RSS/search feeds; it publishes `content-opportunities.json` and can send its separate existing Resend digest.
- Social post collectors write `top_posts.csv`. Available columns include snapshot date, platform, post URL, publication timestamp, type, caption, views, likes, comments, shares, saves, and duration. Coverage depends on each platform's account permissions and API; a missing counter is not zero.
- `.github/content-report-data/snapshots/` stores immutable daily post captures. The repository contains a few captures, not a complete daily 30-day series.
- `.github/workflows/daily-content-report.yml` is the existing hourly-gated report email workflow. It currently defaults to 08:00 Central and sends through the existing Resend setup. This workflow and the existing report generator remain unchanged in this preview milestone.
- `workers/content-intelligence` is a separate, opt-in D1 service. Its schema can store post and metric history, but it is not the source used by this local report preview. The separate Gemini clip-analysis path is not a text strategist service for this report.
- No database migration or Worker change is needed for this preview. No OAuth, Gmail, email-send, or production configuration was touched.

## Local preview added

`scripts/generate_daily_content_intelligence.py` is a separate, preview-only generator. It does not contain a Resend delivery action. The existing scheduled report flow remains available and unchanged pending review of this PDF.

The generator separates report morning from performance date, rejects stale or undated opportunities, groups near-duplicate headlines, calculates performance in code, scales bars to the report maximum with a 1.00x reference, labels posts under 24 hours preliminary, and includes clickable source/post links. It uses first-capture counters from prior posts matched by platform, format, and age within six hours when at least three examples exist. With sparser history it retains lifetime views/day only as a clearly labeled directional reference, never as an age-matched result.

The 100-point editorial score uses audience relevance 25, entertainment 25, timeliness 20, shareability/debate 15, historical performance 10, and production ease 5. Missing historical evidence is omitted from the denominator; the score is normalized over available criteria and reports evidence coverage/confidence separately. Publisher identity and freshness remain eligibility checks. Three primary ideas are selected by default; additional ideas need distinct stories and strong scores. The old recommendations were deterministic rules, not an LLM. The new preview can use the existing Gemini API infrastructure (`GEMINI_API_KEY`, default model `gemini-3.8-flash`) or the optional OpenAI provider. Both require `CONTENT_INTELLIGENCE_AI_ENABLED=true`; otherwise the system reports the exact fallback reason and uses deterministic concepts. Model output is structured and validated; errors fall back safely. The numeric score cannot be changed by the model.

The source collector preserves RSS summaries and, for up to 12 leading stories without a useful RSS excerpt, attempts a bounded unauthenticated fetch of public page metadata. It uses no cookies, login, paywall workaround, or article-body copying. It records publication date, context status, and a public metadata source when available. Event dates and quotes remain blank unless supplied in source data; ambiguous/headline-only stories are visibly flagged for verification. News-source volume is not treated as social demand.

## Actual-data sample provenance

The sample uses the saved November 24 `top_posts.csv` and `content-opportunities.json`. Its capture time is the CSV commit time, November 24 at 4:15 PM CT; the preview is stamped November 25 at 7:00 AM CT. It is historical, not a current November 29 briefing. At report time the post snapshot is 14 hours 45 minutes old and is marked stale. The stored opportunity feed has no article excerpts, so this preview's concepts use titles and source metadata only; the collector now preserves RSS excerpts for future AI input. There is no excerpt to recover without changing the requested historical inputs.

The existing `collect.yml` schedule runs the daily social/metric collectors at 5:00 AM Central; `daily-content-snapshot.yml` separately refreshes main-account posts and TikTok shortly after midnight Central; the report email gate is 8:00 AM Central. Running every collector again for the new report could duplicate API requests, so the normal production path should consume the latest successful existing collection. The new manual validation workflow instead makes one explicitly requested refresh in a clean, temporary checkout and records start/completion time, status, row count, and newest post timestamp per platform. It never commits its temporary data. The current historical sample did not use that scheduled capture and cannot be refreshed retroactively.

## Data field coverage

| Field | Current support | Limitation |
| --- | --- | --- |
| Caption/title and post URL | Collected for many posts | Captions may be absent or generic; title is a shortened caption fallback |
| Publication time and format | Present in `top_posts.csv` | Collector coverage is limited by each source/API and format labels are not uniform |
| Views, likes, comments, shares, saves | Available where the platform grants them | Missing values stay unavailable; meanings differ by platform |
| Video duration | Present in the CSV | Not yet used to normalize the benchmark |
| Thumbnail | Not present in the current report source | No PDF thumbnail is rendered |
| 1h, 3h, 6h, 12h, 24h, 48h, and 7d snapshots | No exact milestone polling is scheduled. Existing saved daily snapshots retain per-post counters and the actual daily capture time. | Daily snapshots can support actual-age comparisons when at least three same-platform/format peers fall within six hours of a post's age. This is a broad peer-matching window, not an exact milestone. Missing ages remain missing. More frequent collection must first pass API cost and rate-limit review. |
| Watch time, percentage watched, retention curve | Not consistently collected in the current source | Excluded; no conclusions are made about retention |
| Followers gained / per-post conversion | Not consistently collected | Excluded |
| Organic versus paid views | Not available in the report source | Excluded; paid distribution can confound comparisons |
| Topic/content category | Can be suggested from available caption and type | No persistent classification model is configured for this report |
| Social trend volume/sentiment | Not connected to report collector | News/RSS is labeled separately from social signals |

## Social trend options and cost notes

- **X:** Official X API v2 offers search, trend, and post metrics on pay-per-use terms. Current official pricing lists posts at $0.005 per post read, trend-count calls at $0.005 recent / $0.010 all, and its Trends resource at $0.010 per resource/request as described in the rate card. A 100-post daily sample is roughly $0.50/day ($15 per 30-day month), before users, calls, and retries; costs can be capped in the console. X pricing is variable and should be rechecked before activation. [Official X API overview](https://docs.x.com/x-api/introduction) · [Official X rate card](https://docs.x.com/x-api/getting-started/pricing)
- **TikTok:** The official Research API is for approved independent/nonprofit/academic research. TikTok explicitly says commercial users are not eligible for Research Tools, so it is not a compliant route for 10K Takes' commercial editorial monitoring. Account-authorized display/creator integrations do not provide broad public trend search. [TikTok Research Tools eligibility](https://developers.tiktok.com/products/research-api/) · [TikTok Research API FAQ](https://developers.tiktok.com/docs/en/research-api-faq/)
- **Instagram/Facebook:** Meta Insights APIs support metrics for connected, authorized professional accounts and Pages; access can require app review and appropriate permissions. This is not a general public conversation/trending-search feed. Continue using the existing authorized own-account/competitor collectors only. [Meta Insights overview](https://developers.facebook.com/docs/insights/overview)
- **Reddit:** Reddit's current terms require a separate agreement for commercial use beyond what is expressly permitted; therefore do not use Reddit API data for this commercial report without written approval. [Reddit Data API terms](https://redditinc.com/policies/data-api-terms)
- **Google Trends:** A Trends API is in limited alpha, so it cannot be assumed available. Until access is granted, use the human-facing Trends Explore/Trending Now pages or omit the signal rather than scrape them. [Google Trends API alpha](https://developers.google.com/search/apis/trends) · [Google Trends guidance](https://developers.google.com/search/docs/monitor-debug/trends-start)
- **YouTube:** The Data API has a default 10,000 units/day for most endpoints and 100 `search.list` calls/day; quota rather than a published per-request fee is the main constraint. It can inform public YouTube conversations but is not a substitute for private own-post retention analytics. [Official YouTube quota calculator](https://developers.google.com/youtube/data/determine_quota_cost)

The existing daily collector already fetches up to 30 recent posts from the owned X account. Under current official pricing, those post reads are about $0.03 if the app qualifies for the $0.001 Owned Reads rate, or $0.15 at the general $0.005 rate, plus about $0.01 for the user lookup. X confirms that repeated reads are generally deduplicated within a 24-hour UTC window, with edge-case caveats. Eligibility depends on the token/app ownership, so budget the conservative **up to $0.16 for a one-time refresh** until confirmed in the Developer Console. The controlled validation performs one refresh and adds no recurring polling schedule. [Official X API pricing and Owned Reads](https://docs.x.com/x-api/getting-started/pricing)

For the other existing collectors, the report adds no new paid provider: YouTube's current three-list-call path is about 3 quota units against the default 10,000-unit daily pool; TikTok's existing `video/list` path makes at most three pages and its documented endpoint limit is 600 requests/minute; Meta Graph/Instagram calls are quota-limited, with usage available through response headers and the Meta app dashboard. These are limits, not a guarantee that a particular credential has remaining quota. A one-time refresh is low-volume relative to those documented limits; do not add milestone polling until actual account usage and X Owned Reads eligibility are checked. [YouTube quota calculator](https://developers.google.com/youtube/data/determine_quota_cost) · [TikTok rate limits](https://developers.tiktok.com/docs/en/tiktok-api-v2-rate-limit) · [Meta Graph API rate limits](https://developers.facebook.com/docs/graph-api/overview/rate-limiting/)

## AI and operating costs

The prior preview footer did not mean a model call had failed: its generator explicitly required an opt-in flag and an API key. The active `daily-content-report.yml` still uses the old generator and does not pass the Gemini secret. The separate clip-analysis workflow uses `GEMINI_API_KEY`; the secret cannot be read from this local environment. Therefore, the historical PDF used fallback content and no real model call has been verified. The manual live-validation workflow now opts in to the existing `gemini-3.8-flash` model and uses that repository secret without printing it. It logs the model, API-reported input/output tokens, estimated cost, and safe fallback reason in the report JSON and run summary. It is limited to one request per generator run, 20,000 estimated input tokens, and 1,800 output tokens.

At the application caps (20,000 input and 1,800 output tokens), Gemini 3.8 Flash Standard paid-tier usage is at most about **$0.0218 per report through Dec. 31, 2026** and **$0.0435 from Jan. 1, 2027**; at one scheduled report each day that is about **$0.65 or $1.31 per 30 reports**. These are conservative token-rate estimates, not a billing guarantee. No Google Search grounding is used. Google's paid tier says content is not used to improve products. [Official Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output)

The request and token limits are application-level per run. They do not form a hard monthly dollar cap: repeated manual runs can each consume up to the per-run limit, and Google Cloud budget alerts are alerts rather than an application-enforced spending stop. The $5 monthly target assumes one scheduled report per day; keep manual validation to one run unless reviewing actual usage first. A true cumulative monthly cap would require a persistent usage ledger or a dedicated provider project/key with an enforced quota.

**The owner has approved the $5/month AI budget.** The new manual workflow is configured to make one Gemini request when dispatched, but it has not yet run against the repository secret. Scheduled production delivery remains on the existing workflow until the live artifact is reviewed.

The Version 3 sample is not the fresh live report requested for validation. A local run cannot access repository Actions secrets, the local GitHub CLI is unavailable, and the active scheduled workflow still runs the existing report path. No live collectors or Gemini calls were triggered, no live report was generated, and no new email was sent. The exact next action is to push this local branch, then manually run **Daily Content Intelligence live validation** from GitHub Actions. It will use the existing `GEMINI_API_KEY` secret, make one bounded AI request, and publish the PDF/JSON as a 30-day Actions artifact without email or repository commits. Review the collector result for each platform before treating it as current.

The existing Resend free tier currently includes 3,000 emails/month and 100/day, sufficient for one daily report if the existing account and sender remain eligible. No additional email provider is proposed. [Resend pricing](https://resend.com/pricing)

The existing runner already performs a report workflow; a public GitHub repository's standard hosted Actions minutes are free, while private repositories draw from the account allowance and may incur charges beyond it. [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)

## Dashboard and privacy constraint

The dashboard is static GitHub Pages. Its PIN is checked in browser JavaScript and is not server-side authentication. Repository data and published paths must be treated as public. Publishing a PDF with internal recommendations to GitHub Pages would make it directly fetchable and would not satisfy an assumption of private report access. The PDF remains a local preview until the owner accepts public access or approves a genuinely private delivery/storage destination. The existing public dashboard and CSV remain unchanged.

## Tests and visual validation

- Added tests for report/performance date separation, duplicate-story consolidation, freshness filtering, read-only previews, score weights and missing-history handling, new hooks, cross-platform caption grouping, age-matched benchmarks, source excerpt preservation, and AI request gating/schema context.
- Existing daily report, weekly report, and collector tests pass with the full test suite.
- The actual-data preview was rendered with ReportLab, checked as exactly 2 US Letter pages, and visually reviewed. It identifies the same Minnesota hot-takes caption on Instagram, Facebook, and Threads, including 11.32x Instagram and 7.86x Facebook. These values use a legacy non-age-matched comparison, are preliminary, and are treated as a test signal rather than causal evidence. The report used the deterministic editorial fallback because AI is disabled and no API key was configured.
- No thumbnail field exists in the historical collector export; none was invented or rendered.
- No email delivery, workflow schedule change, Dashboard publish, Gmail connection, API secret, or production deployment occurred.

## Next implementation sequence

1. Owner reviews the local sample PDF and decides whether the report's opportunity and performance presentation is acceptable.
2. Confirm the report's access model before dashboard history/download; GitHub Pages is public even behind its client-side PIN.
3. If AI summaries are wanted, approve a provider/model and token budget, then add its API secret in repository Actions secrets. Keep deterministic fallback and schema validation.
4. After sample and access approval, update the active workflow to generate the new PDF, set the delivery gate to 07:00 `America/Chicago`, and attach it through the existing Resend route. Preserve manual preview and explicit manual send/resend.
5. Run representative normal, game-day, slow-news, empty-post, large-outlier, widespread-underperformance, stale-source, missing-metric, DST, and delivery-failure tests in CI; then deploy the workflow/dashboard changes through the normal review and rollback process.

Rollback for code is to restore the prior workflow and `scripts/generate_daily_content_report.py`. No schema rollback is needed. Preserve saved immutable report snapshots and delivery-status files during rollback.
