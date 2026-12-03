# Content Intelligence workspace review

The dashboard keeps the daily performance report in the email delivery workflow. Content Intelligence now loads its published data when opened and keeps the selected workspace, filters, and tool input in memory as you move between tabs.

| Workspace | Changes |
| --- | --- |
| Overview | Shows Worker-backed historical signals, comparison evidence, experiment suggestions, and six shortcuts. The data health indicator reports partial coverage and stale source data. |
| Opportunities | Pairs the published ranked opportunities with original 10K Takes creative formats and a separate source-headline list. Save, dismiss, mark created, and restore are browser-local. The editorial ranking belongs to the source opportunity. |
| Competitors | Shows a filtered grid of eligible public posts, original-post links, adaptation ideas, and the existing directory. Settings identifies the published collection failure. |
| Experiments | Reads the existing browser experiment key in place. Adds status views, import/export, linked posts, manual measurements at fixed ages, median comparisons, and explicit outcomes. A supported result requires the planned sample in both groups and a written conclusion. |
| AI Tools | Moves the private Clip Strategist, evidence search, and searchable Post Analyzer into their own views. The Clip Strategist keeps the existing R2 upload and job lifecycle. |

## Interfaces and data

- `index.html` defines the workspace markup and keeps the existing post and private clip integrations. The standalone daily performance interface was removed. Its analysis functions remain in the file.
- `assets/content-intelligence.js` contains navigation, source loading, evidence drawers, opportunity triage, competitor discovery, and experiment management. `assets/content-intelligence.css` defines the responsive presentation.
- The dashboard reads the existing static CSV and JSON files and the configured Worker’s `GET /v1/recommendations` endpoint. Browsing tabs reuses loaded data. Explicit refresh reloads the relevant source. No new API routes, migrations, paid services, or scheduled requests were added.
- Private video requests keep the existing session or opt-in browser storage, access token, allowlisted Worker origin configuration, upload signing, and processing instructions. Private work uses the existing service limits and may incur the same costs as before.
- The daily email is the delivery path for the PDF. The dashboard omits a PDF link because the existing report workflow does not expose a secure retrieval route.
- The published Instagram snapshot records Meta OAuth error 190 with subcode 463 across 41 requests. Refresh the authorized Business Discovery credential in the existing Actions secret before rerunning collection. Account eligibility can be checked after authorization works.

## Review scope and remaining work

The published latest-post snapshot does not establish exact 24-hour or seven-day performance for arbitrary experiment posts. Enter an observed measurement for the selected age and metric. Older experiments remain accessible through the same browser key. JSON export/import provides a manual transfer path while centralized experiments and shared idea status await an authenticated workspace storage design. Automatic experiment results, learning from completed experiments, and use of historical content performance in the Clip Strategist remain future integrations.

Local Chromium checks covered all five workspaces on desktop and mobile, including navigation, filter persistence, opportunity actions, legacy experiment access, evidence drawers, and private job listing, analysis results, and upload through simulated Worker and R2 endpoints. The 54 Python regression tests and four new JavaScript tests passed. The Python suite exercises PDF generation and email delivery with mocked provider responses. Live private upload, Gemini processing, and production email delivery are outside these verification results.
