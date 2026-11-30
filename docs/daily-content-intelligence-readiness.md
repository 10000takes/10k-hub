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

The 100-point editorial score uses audience relevance 25, entertainment 25, timeliness 20, shareability/debate 15, historical performance 10, and production ease 5. Missing historical evidence earns zero points. Publisher identity and freshness are eligibility checks. Three primary ideas are selected by default; two additional opportunities are included only when distinct and high scoring. The old report recommendation path was not calling an LLM: its hooks came from fixed templates in the existing opportunity collector. The new preview has an optional structured OpenAI Responses API path, explicitly disabled unless `CONTENT_INTELLIGENCE_AI_ENABLED=true` and `OPENAI_API_KEY` is available. It receives story titles, preserved publisher excerpts when present, timing, team, and owned-post evidence. The request is stateless and validated; errors fall back to deterministic concepts. The report does not equate news publisher volume with social demand.

## Actual-data sample provenance

The sample uses the saved November 24 `top_posts.csv` and `content-opportunities.json`. Its capture time is the CSV commit time, November 24 at 4:15 PM CT; the preview is stamped November 25 at 7:00 AM CT. It is historical, not a current November 29 briefing. At report time the post snapshot is 14 hours 45 minutes old and is marked stale. The stored opportunity feed has no article excerpts, so this preview's concepts use titles and source metadata only; the collector now preserves RSS excerpts for future AI input. There is no excerpt to recover without changing the requested historical inputs.

The existing daily snapshot workflow refreshes the available main-account collectors and TikTok shortly after midnight Central, ahead of the existing 8:00 AM report gate. This preview did not use that scheduled capture, and I did not trigger live collectors or change either workflow. The dated historical sample cannot be refreshed retroactively. The current collector steps can continue after an individual collector error, so a capture timestamp alone cannot certify each platform API succeeded; the PDF reports age and missing-platform rows but does not claim complete API coverage.

## Data field coverage

| Field | Current support | Limitation |
| --- | --- | --- |
| Caption/title and post URL | Collected for many posts | Captions may be absent or generic; title is a shortened caption fallback |
| Publication time and format | Present in `top_posts.csv` | Collector coverage is limited by each source/API and format labels are not uniform |
| Views, likes, comments, shares, saves | Available where the platform grants them | Missing values stay unavailable; meanings differ by platform |
| Video duration | Present in the CSV | Not yet used to normalize the benchmark |
| Thumbnail | Not present in the current report source | No PDF thumbnail is rendered |
| First-hour / first-24-hour snapshots | Not reliably available in this sparse snapshot history | Use age-matched first-capture peers when at least three exist; otherwise label legacy lifetime views/day as directional only |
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

The lowest-cost first step is to keep the current news/RSS opportunity feed, label it as news evidence, and add no new social data provider yet. A small X read test could be budgeted at about $15/month for 100 unique post reads/day, but should be capped and separately approved. Do not scrape logged-in sites or use unofficial endpoints.

## AI and operating costs

No report-specific LLM endpoint or API key is configured in the existing workflow. The current feed's generated hooks are heuristics, not AI interpretation. Therefore, the preview does not claim AI authorship and uses deterministic summaries only. If approved later, a server-side API call with Structured Outputs can return a strict editorial schema, with numerical calculations kept in code and external content treated as untrusted input. OpenAI documents Structured Outputs and the Responses API; any API key must be an Actions secret and a failing call must fall back to the deterministic report. [Structured Outputs documentation](https://developers.openai.com/api/docs/guides/structured-outputs)

As an order-of-magnitude example only, 20,000 input and 2,000 output tokens/day on GPT-6.1 Terra's current $0.50/M input and $2.50/M output rates would be about $0.015/day or $0.45/month. The request caps output at 2,600 tokens; actual input varies with story count and excerpts. Recheck price and model availability before adding a secret. [Official OpenAI API pricing](https://developers.openai.com/api/docs/pricing)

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
