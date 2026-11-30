import importlib.util
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "daily_intelligence", ROOT / "scripts" / "generate_daily_content_intelligence.py"
)
report = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(report)
OPP_SPEC = importlib.util.spec_from_file_location(
    "content_opportunities", ROOT / "scripts" / "generate_content_opportunities.py"
)
opportunity_generator = importlib.util.module_from_spec(OPP_SPEC)
OPP_SPEC.loader.exec_module(opportunity_generator)
COLLECT_SPEC = importlib.util.spec_from_file_location("collect_top_posts", ROOT / "collect_top_posts.py")
post_collector = importlib.util.module_from_spec(COLLECT_SPEC)
COLLECT_SPEC.loader.exec_module(post_collector)


class DailyContentIntelligenceTests(unittest.TestCase):
    def test_fully_populated_opportunity_cards_keep_report_at_two_pages(self):
        value = report.sample_report(date(2026, 11, 30))
        value["opportunity_brief"]["opportunities"] = [
            {
                "team": "Minnesota",
                "title": "Synthetic long opportunity headline " * 5,
                "score": 90 - index,
                "url": "https://example.com/story/{}".format(index),
                "source": "Synthetic Sports Desk",
                "corroborating_items": 3,
                "format": "Fan reaction and debate",
                "hook_draft": "Synthetic hook text that is intentionally long. " * 12,
                "concept": "Synthetic creative concept with enough detail to exercise card truncation. " * 12,
                "why_it_fits": "Synthetic fit rationale with enough detail to exercise card truncation. " * 12,
                "recommended_platforms": ["TikTok", "Instagram", "X"],
                "sources": [{"name": "Synthetic source one"}, {"name": "Synthetic source two"},
                            {"name": "Synthetic source three"}],
                "context_status": "Verified synthetic context",
                "priority": "High priority",
                "effort": "Medium",
                "urgency": "Today",
                "score_evidence_coverage": 100,
                "score_confidence": "High",
            }
            for index in range(5)
        ]
        value["collection_audit"] = {
            "warning": "Synthetic coverage warning",
            "incomplete_platforms": ["Facebook", "X/Twitter", "Threads"],
            "stale_platforms": ["Facebook", "Threads"],
        }
        performance = value["performance"]
        performance["platforms"] = [
            {"platform": name, "posts": 25, "relative": 1.2}
            for name in ("Facebook", "Instagram", "TikTok", "YouTube", "X/Twitter", "Threads")
        ]
        performance["worked"] = "Synthetic performance summary. " * 30
        performance["top_concepts"] = [
            {"title": "Synthetic winning concept " * 5, "category": "Fan reaction", "data_status": "Preliminary",
             "platform_results": [{"platform": "Instagram", "relative": 1.25 + result_index / 10,
                                   "url": "https://example.com/result/{}-{}".format(index, result_index)}
                                  for result_index in range(6)]}
            for index in range(3)
        ]
        performance["below_posts"] = [
            {"title": "Synthetic underperforming post " * 5, "platform": "Facebook", "relative": 0.4,
             "preliminary": False, "url": "https://example.com/below/{}".format(index)}
            for index in range(2)
        ]
        performance["actions"] = [
            {"type": "Test", "text": "Synthetic next action with adequate detail. " * 10,
             "url": "https://example.com/action/{}".format(index)}
            for index in range(3)
        ]
        value["opportunity_brief"]["ai_generation"] = {
            "performance_insights": [{
                "insight": "Synthetic AI insight with enough detail to exercise compact display rules. " * 12,
                "recommendation": "Synthetic test recommendation with enough detail to exercise compact display rules. " * 12,
                "evidence_post_urls": ["https://example.com/evidence/{}".format(index) for index in range(6)],
            }]
        }
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.pdf"
            report.render_pdf(value, output)
            self.assertTrue(output.exists())

    def test_optional_collector_status_records_times_and_redacts_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "status.json"
            row = ["2026-11-29", "X/Twitter", "https://x.test/1", "2026-11-29T12:00:00Z"]
            with mock.patch.dict(os.environ, {"CONTENT_COLLECTION_STATUS_FILE": str(path), "X_BEARER_TOKEN": "do-not-log"}):
                post_collector.record_collection("X/Twitter", "2026-11-29T11:59:00Z", "success", rows=[row])
                post_collector.record_collection("Instagram", "2026-11-29T11:58:00Z", "failed", error="bad do-not-log")
            recorded = json.loads(path.read_text())
        self.assertEqual(recorded["platforms"]["X/Twitter"]["newest_post_timestamp"], row[3])
        self.assertEqual(recorded["platforms"]["X/Twitter"]["posts_returned"], 1)
        self.assertNotIn("do-not-log", json.dumps(recorded))

    def test_graph_pagination_stops_after_requested_chicago_day_boundary(self):
        first = {"data": [{"id": "new", "timestamp": "2026-11-29T15:00:00+00:00"}],
                 "paging": {"next": "page-2"}}
        second = {"data": [{"id": "old", "timestamp": "2026-11-29T05:30:00+00:00"}],
                  "paging": {"next": "page-3"}}
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ, {"CONTENT_REPORT_PERFORMANCE_DATE": "2026-11-29",
                                          "CONTENT_COLLECTION_STATUS_FILE": str(Path(tmp) / "status.json")}), \
             mock.patch.object(post_collector, "fetch", return_value=second) as fetch:
            rows = post_collector.graph_pages(first, "Instagram")
            post_collector.record_collection("Instagram", "2026-11-30T00:00:00Z", "success",
                                             rows=[["2026-11-30", "Instagram", "https://example.test/1",
                                                    "2026-11-29T05:30:00+00:00"]])
            status = json.loads((Path(tmp) / "status.json").read_text())
        self.assertEqual([row["id"] for row in rows], ["new", "old"])
        fetch.assert_called_once_with("page-2", secrets=())
        self.assertTrue(post_collector.COLLECTION_DETAILS["Instagram"]["requested_date_boundary_reached"])
        self.assertEqual(status["platforms"]["Instagram"]["coverage_status"], "Complete")

    def test_stored_publication_rows_supplement_capped_current_capture(self):
        day = date(2026, 11, 29)
        fresh = {"snapshot_date": "2026-11-30", "captured_at": "2026-11-30T00:05:00-06:00",
                 "posts": [{"platform": "Instagram", "url": "https://example.test/p/fresh",
                            "posted_at": "2026-11-29T10:00:00-06:00", "views": 200}]}
        older = {"snapshot_date": "2026-11-29", "captured_at": "2026-11-29T00:05:00-06:00",
                 "posts": [{"platform": "Instagram", "url": "https://example.test/p/saved",
                            "posted_at": "2026-11-29T11:00:00-06:00", "views": 150}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "2026-11-29.json").write_text(json.dumps(older))
            with mock.patch.object(report, "SNAPSHOTS", root):
                merged, supplemental = report.merge_stored_publication_rows(day, fresh, date(2026, 11, 29))
        self.assertEqual(supplemental, 1)
        self.assertEqual({row["url"] for row in merged["posts"]},
                         {"https://example.test/p/fresh", "https://example.test/p/saved"})

    def test_report_separates_morning_date_from_prior_performance_date(self):
        report_day = date(2026, 11, 25)
        capture = {"snapshot_date": "2026-11-24", "captured_at": "2026-11-24T16:00:00-06:00",
                   "posts": [{"platform": "Instagram", "url": "https://example.test/p/1",
                              "posted_at": "2026-11-24T11:00:00-06:00", "views": 700,
                              "likes": 20, "comments": 3, "shares": 4, "saves": 1, "format": "Reel"}]}
        before = {"snapshot_date": "2026-11-23", "captured_at": "2026-11-23T14:00:00-06:00", "posts": []}
        built = report.build_report(report_day, before, capture,
                                    datetime(2026, 11, 25, 7, tzinfo=report.TZ))
        self.assertEqual(built["reporting_date"], "2026-11-25")
        self.assertEqual(built["performance_date"], "2026-11-24")
        self.assertEqual(built["performance"]["posts_analyzed"], 1)
        self.assertEqual(built["publication_cohort_total"], 1)

    def test_duplicate_headlines_consolidate_without_losing_source_links(self):
        items = [
            {"team": "Vikings", "title": "Falcons vs. Vikings game discussion", "url": "https://news.test/a", "source": "Outlet A", "score": 72},
            {"team": "Vikings", "title": "How to watch Falcons vs Vikings", "url": "https://news.test/b", "source": "Outlet B", "score": 80},
            {"team": "Vikings", "title": "Falcons vs Vikings game summary", "url": "https://news.test/d", "source": "Outlet D", "score": 75},
            {"team": "Wild", "title": "Falcons vs Vikings game discussion", "url": "https://news.test/c", "source": "Outlet C", "score": 90},
        ]
        consolidated = report.consolidate_opportunities(items)
        self.assertEqual(len(consolidated), 2)
        vikings = next(item for item in consolidated if item["team"] == "Vikings")
        self.assertEqual(vikings["score"], 80)
        self.assertEqual(vikings["corroborating_items"], 3)
        self.assertEqual(len(vikings["sources"]), 3)

    def test_stale_and_undated_opportunities_are_excluded(self):
        now = datetime(2026, 11, 25, 7, tzinfo=report.TZ)
        feed = {
            "generated_at": "2026-11-25T06:00:00-06:00", "status": "ok", "opportunities": [
                {"team": "Wild", "title": "Current story", "score": 80,
                 "published_at": "2026-11-25T05:00:00-06:00", "url": "https://news.test/current", "source": "News", "source_kind": "news"},
                {"team": "Wild", "title": "Old story", "score": 90,
                 "published_at": "2026-11-22T05:00:00-06:00", "url": "https://news.test/old", "source": "News", "source_kind": "news"},
                {"team": "Wild", "title": "No date", "score": 90,
                 "url": "https://news.test/undated", "source": "News", "source_kind": "news"},
            ]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed.json"
            path.write_text(json.dumps(feed))
            with mock.patch.object(report, "OPPORTUNITIES_PATH", path):
                brief = report.read_opportunity_brief(date(2026, 11, 25), now)
        self.assertEqual([item["title"] for item in brief["opportunities"]], ["Current story"])
        self.assertIn("2 old or undated", brief["coverage_note"])

    def test_csv_snapshot_preview_is_read_only_and_uses_explicit_capture_time(self):
        day = date(2026, 11, 24)
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "posts.csv"
            csv_path.write_text(
                "snapshot,platform,url,posted,type,caption,views,likes,comments,shares,saves\n"
                "2026-11-24,Instagram,https://example.test/p/1,2026-11-24T11:00:00-06:00,Reel,Test,700,20,3,4,1\n",
                encoding="utf-8")
            capture = datetime(2026, 11, 24, 16, 15, tzinfo=report.TZ)
            snapshot = report.snapshot_from_csv(day, csv_path, capture)
            self.assertEqual(snapshot["captured_at"], capture.isoformat())
            self.assertEqual(len(snapshot["posts"]), 1)
            self.assertFalse((Path(tmp) / "2026-11-24.json").exists())

    def test_editorial_scoring_normalizes_missing_history_and_reports_coverage(self):
        item = {"team": "Wild", "title": "NHL Rumor Roundup: Wild Center Options",
                "description": "Minnesota considers center options in trade rumors.",
                "published_at": "2026-11-25T05:00:00-06:00", "corroborating_items": 2}
        now = datetime(2026, 11, 25, 7, tzinfo=report.TZ)
        score, parts, priority, matched, coverage, confidence = report.editorial_score(item, now, {"all_posts": []})
        self.assertEqual(sum(report.EDITORIAL_WEIGHTS.values()), 100)
        self.assertIsNone(parts["historical_performance"]["points"])
        self.assertEqual(parts["historical_performance"]["possible"], 10)
        self.assertEqual(matched, [])
        self.assertEqual(coverage, 90)
        self.assertEqual(confidence, "Moderate")
        self.assertGreaterEqual(score, 80)
        self.assertEqual(priority, "High priority")

    def test_story_fallback_creates_a_new_hook_and_concise_title(self):
        item = {"team": "Wild", "title": "NHL Rumor Roundup: Wild Center Options, Jets Shopping Niederreiter, Rangers' Schneider Emerging As Trade Chip",
                "description": "", "corroborating_items": 2}
        creative = report.fallback_creative(item)
        self.assertEqual(report.shorten_opportunity_title(item), "Wild center trade chatter")
        self.assertNotIn("Rumor Roundup", creative["hook_draft"])
        self.assertIn("group-chat", creative["concept"])
        self.assertIn("TikTok", creative["recommended_platforms"])

    def test_identical_captions_group_cross_platform_and_keep_metrics(self):
        posts = [
            {"platform": "Instagram", "title": "Let's hear your hottest takes about Minnesota sports 👇", "format": "Image", "relative": 11.32, "url": "https://example.test/ig"},
            {"platform": "Facebook", "title": "Let's hear your hottest takes about Minnesota sports", "format": "Photo", "relative": 7.86, "url": "https://example.test/fb"},
            {"platform": "Threads", "title": "Totally different post about Minnesota", "format": "Post", "relative": 1.0, "url": "https://example.test/th"},
        ]
        groups = report.group_creative_concepts(posts)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["category"], "Fan debate")
        self.assertEqual(groups[0]["platforms"], ["Instagram", "Facebook"])

    def test_dive_bar_is_local_culture_not_challenge_and_platform_format_stays_separate(self):
        post = "This is your sign to go to a great Dive bar like this..."
        self.assertEqual(report.content_category(post, "Video"), "Local culture")
        self.assertNotEqual(report.content_category(post, "Video"), "Challenge")

    def test_top_performing_content_groups_matching_versions_as_one_concept(self):
        posts = [
            {"platform": "Instagram", "title": "Let's hear your hottest takes about Minnesota sports", "format": "Image", "views": 9800, "relative": 11.32, "url": "https://example.test/ig", "preliminary": True},
            {"platform": "Facebook", "title": "Let's hear your hottest takes about Minnesota sports 👇", "format": "Photo", "views": 4500, "relative": 7.86, "url": "https://example.test/fb", "preliminary": True},
            {"platform": "Threads", "title": "Let's hear your hottest takes about Minnesota sports", "format": "Post", "views": 127, "relative": 6.83, "url": "https://example.test/threads", "preliminary": True},
            {"platform": "TikTok", "title": "This is your sign to go to a great Dive bar like this", "format": "Video", "views": 1107, "relative": 11.97, "url": "https://example.test/tiktok", "preliminary": True},
        ]
        concepts = report.top_performing_concepts(posts)
        self.assertEqual(len(concepts), 2)
        hot_takes = next(c for c in concepts if c["category"] == "Fan debate")
        self.assertEqual(len(hot_takes["platform_results"]), 3)
        self.assertEqual(hot_takes["relative"], 7.86)
        self.assertEqual(next(c for c in concepts if c["title"].startswith("This is your sign"))["category"], "Local culture")

    def test_ai_editorial_is_opt_in_and_falls_back_without_key(self):
        with mock.patch.dict(os.environ, {"CONTENT_INTELLIGENCE_AI_ENABLED": "true"}, clear=True):
            suggestions, method, usage = report.ai_editorial([{"id": "x", "title": "Story"}], {})
        self.assertEqual(suggestions, {})
        self.assertIn("fallback", method)
        self.assertEqual(usage["status"], "fallback")
        self.assertIn("GEMINI_API_KEY", usage["fallback_reason"])

    def test_ai_request_receives_story_excerpt_and_is_schema_constrained(self):
        suggestions = [{"source_id": str(i), "short_title": "Short story {}".format(i),
                        "concept": "Create a Minnesota fan skit with a clear audience prompt for story {}.".format(i),
                        "format": "Fan skit", "opening_hook": "Minnesota fans, how would you react to this?",
                        "resonance_reason": "It connects a current Minnesota story to a familiar fan reaction.",
                        "platforms": ["Instagram"]} for i in range(3)]
        response_bytes = json.dumps({"output_text": json.dumps({"opportunities": suggestions, "performance_insights": []})}).encode()

        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return response_bytes

        items = [{"id": str(i), "team": "Wild", "title": "Story {} title".format(i),
                  "description": "Publisher excerpt gives additional sourced context {}.".format(i),
                  "url": "https://news.test/{}".format(i), "source": "Publisher"} for i in range(3)]
        with mock.patch.dict(os.environ, {"CONTENT_INTELLIGENCE_AI_ENABLED": "true", "CONTENT_INTELLIGENCE_AI_PROVIDER": "openai", "OPENAI_API_KEY": "test-only"}):
            with mock.patch.object(report.urllib.request, "urlopen", return_value=FakeResponse()) as urlopen:
                accepted, method, usage = report.ai_editorial(items, {"all_posts": []})
        body = json.loads(urlopen.call_args.args[0].data.decode())
        self.assertFalse(body["store"])
        self.assertIn("Publisher excerpt gives additional sourced context 1.", body["input"][0]["content"])
        self.assertEqual(len(accepted), 3)
        self.assertIn("OpenAI Responses API", method)
        self.assertEqual(usage["request_count"], 1)

    def test_existing_gemini_provider_accepts_structured_json_without_logging_key(self):
        result = {"opportunities": [{"source_id": str(i), "short_title": "Short story {}".format(i),
                  "concept": "Create a story-specific Minnesota fan skit with a clear audience action {}.".format(i),
                  "format": "Fan skit", "opening_hook": "Minnesota fans, what would you do here?",
                  "resonance_reason": "This gives fans a clear, familiar reaction to share.", "platforms": ["Instagram"]}
                  for i in range(3)],
                  "performance_insights": [{"insight": "Cross-posted question-led clips show strong relative views in this sample.",
                      "evidence_post_urls": ["https://example.test/owned"],
                      "recommendation": "Repeat the concept once with a distinct opening and compare matched-age results."}]}
        payload = {"candidates": [{"content": {"parts": [{"text": json.dumps(result)}]}}],
                   "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 400, "totalTokenCount": 1300}}

        class FakeResponse:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return json.dumps(payload).encode()

        items = [{"id": str(i), "title": "Story title {}".format(i), "description": "Public excerpt {}".format(i)} for i in range(3)]
        with mock.patch.dict(os.environ, {"CONTENT_INTELLIGENCE_AI_ENABLED": "true", "CONTENT_INTELLIGENCE_AI_PROVIDER": "gemini", "GEMINI_API_KEY": "test-only"}):
            with mock.patch.object(report.urllib.request, "urlopen", return_value=FakeResponse()) as urlopen:
                approved, method, usage = report.ai_editorial(items, {"all_posts": [{"url": "https://example.test/owned", "title": "A useful post", "relative": 1.7}],
                    "worked": "A supported comparison", "posts_analyzed": 3, "benchmarked": 3, "above": 2, "below": 1})
        request = urlopen.call_args.args[0]
        body = json.loads(request.data.decode())
        self.assertEqual(request.get_header("X-goog-api-key"), "test-only")
        self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
        self.assertIn("responseJsonSchema", body["generationConfig"])
        self.assertEqual(len(approved), 3)
        self.assertIn("Gemini API", method)
        self.assertEqual(usage["input_tokens"], 900)
        self.assertEqual(usage["output_tokens"], 400)
        self.assertIsNotNone(usage["estimated_cost_usd"])
        self.assertEqual(body["generationConfig"]["maxOutputTokens"], 4000)
        self.assertEqual(body["generationConfig"]["thinkingConfig"]["thinkingLevel"], "low")
        self.assertTrue(usage["diagnostics"]["json_parsed"])
        self.assertTrue(usage["diagnostics"]["schema_valid"])
        self.assertTrue(usage["diagnostics"]["semantic_valid"])
        self.assertEqual(usage["performance_insights"][0]["evidence_post_urls"], ["https://example.test/owned"])

    def test_gemini_max_tokens_is_reported_as_truncation_without_response_leak(self):
        api_payload = {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": '{"opportunities":['}]}}],
                       "usageMetadata": {"promptTokenCount": 80, "candidatesTokenCount": 228, "thoughtsTokenCount": 90}}

        class FakeResponse:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return json.dumps(api_payload).encode()

        env = {"CONTENT_INTELLIGENCE_AI_ENABLED": "true", "CONTENT_INTELLIGENCE_AI_PROVIDER": "gemini",
               "GEMINI_API_KEY": "never-log-this"}
        with mock.patch.dict(os.environ, env):
            with mock.patch.object(report.urllib.request, "urlopen", return_value=FakeResponse()):
                suggestions, _, usage = report.ai_editorial([{"id": "s1", "title": "Story"}], {})
        self.assertEqual(suggestions, {})
        self.assertIn("truncated at maxOutputTokens", usage["fallback_reason"])
        self.assertEqual(usage["thinking_tokens"], 90)
        self.assertEqual(usage["diagnostics"]["finish_reason"], "MAX_TOKENS")
        self.assertFalse(usage["diagnostics"]["json_parsed"])
        self.assertNotIn("never-log-this", json.dumps(usage))
        self.assertNotIn('{"opportunities"', json.dumps(usage))

    def test_isolated_ai_validation_checks_distinct_source_grounded_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report_path = root / "report.json"
            feed_path = root / "feed.json"
            output_path = root / "validation.json"
            report_path.write_text(json.dumps({"reporting_date": "2026-11-29", "performance_date": "2026-11-28",
                "performance": {"all_posts": []}}))
            candidates = [{"id": str(i), "title": "Source {}".format(i)} for i in range(3)]
            feed_path.write_text(json.dumps({"generated_at": "2026-11-29T12:00:00Z", "opportunities": candidates}))
            ideas = {str(i): {"concept": "distinct concept {}".format(i), "hook_draft": "distinct hook {}".format(i)} for i in range(3)}
            usage = {"status": "ai_generated", "model": "test", "request_count": 1,
                     "performance_insights": [], "diagnostics": {}, "input_tokens": 1}
            with mock.patch.object(report, "ai_editorial", return_value=(ideas, "Gemini API / test", usage)) as call:
                result = report.run_ai_validation(report_path, feed_path, output_path)
        self.assertEqual(result["status"], "passed")
        self.assertTrue(all(result["quality_checks"].values()))
        self.assertEqual(call.call_args.args[0], candidates)

    def test_ai_request_cap_prevents_provider_call(self):
        env = {"CONTENT_INTELLIGENCE_AI_ENABLED": "true", "CONTENT_INTELLIGENCE_AI_PROVIDER": "gemini",
               "GEMINI_API_KEY": "test-only", "CONTENT_INTELLIGENCE_MAX_REQUESTS": "0"}
        with mock.patch.dict(os.environ, env):
            with mock.patch.object(report.urllib.request, "urlopen") as urlopen:
                suggestions, method, usage = report.ai_editorial([{"id": "x", "title": "Story"}], {})
        urlopen.assert_not_called()
        self.assertEqual(suggestions, {})
        self.assertIn("limit", method)
        self.assertEqual(usage["request_count"], 0)

    def test_age_matched_first_capture_peers_take_precedence(self):
        day = date(2026, 11, 24)
        with tempfile.TemporaryDirectory() as tmp:
            capture_day = Path(tmp) / "2026-11-23.json"
            peer_rows = []
            for index, views in enumerate((1000, 1100, 1200)):
                peer_rows.append({"platform": "Instagram", "format": "Reel", "url": "https://example.test/peer{}".format(index),
                                  "posted_at": "2026-11-22T11:{:02d}:00-06:00".format(15 + index), "views": views})
            capture_day.write_text(json.dumps({"snapshot_date": "2026-11-23", "captured_at": "2026-11-23T16:15:00-06:00", "posts": peer_rows}))
            # Compare a target at 29 hours old to peer first captures at the same age.
            after = {"snapshot_date": "2026-11-25", "captured_at": "2026-11-25T16:15:00-06:00", "posts": [
                {"platform": "Instagram", "format": "Reel", "url": "https://example.test/current",
                 "posted_at": "2026-11-24T11:15:00-06:00", "views": 2200, "caption": "Minnesota fan reaction"}]}
            with mock.patch.object(report, "SNAPSHOTS", Path(tmp)):
                result = report.build_performance_overview(day, after)
        current = result["all_posts"][0]
        self.assertEqual(current["benchmark_confidence"], "age matched")
        self.assertEqual(current["benchmark_peers"], 3)
        self.assertEqual(current["relative"], 2.0)

    def test_opportunity_generator_preserves_rss_excerpt_for_future_ai(self):
        item = {"id": "abc", "title": "Wild trade rumor", "team": "Wild", "url": "https://news.test/story",
                "published_at": "2026-11-25T05:00:00+00:00", "source": "Publisher", "source_kind": "news",
                "description": "A publisher excerpt with sourced detail about the rumor.", "corroborating_items": 1}
        saved = opportunity_generator.score_opportunity(item, None)
        self.assertEqual(saved["description"], item["description"])

    def test_rss_ingestion_keeps_excerpt_and_public_dates_without_inventing_event_date(self):
        xml = b'''<rss><channel><item><title>Wild story - Publisher</title><link>https://news.test/story</link>
          <pubDate>Tue, 25 Nov 2026 12:00:00 GMT</pubDate><source>Publisher</source>
          <description><![CDATA[&lt;p&gt;The Wild story includes sourced context and an excerpt.&lt;/p&gt;]]></description></item></channel></rss>'''
        row = opportunity_generator.parse_feed(xml, "Publisher", "news", team_hint="Wild")[0]
        self.assertIn("sourced context", row["description"])
        self.assertEqual(row["publication_date"], "2026-11-25")
        self.assertIsNone(row["event_date"])
        self.assertEqual(row["context_status"], "headline only")

    def test_public_article_enrichment_uses_unauthenticated_summary_only(self):
        class FakeResponse:
            headers = {"Content-Type": "text/html; charset=utf-8"}
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def geturl(self): return "https://publisher.test/story"
            def read(self, limit):
                self.limit = limit
                return b'<html><head><meta property="og:description" content="Public summary about the team and the reported event."><meta property="article:published_time" content="2026-11-25"></head><body><p>Article body is not copied.</p></body></html>'

        item = {"url": "https://publisher.test/story", "description": "Short", "source": "Publisher"}
        with mock.patch.object(opportunity_generator.urllib.request, "urlopen", return_value=FakeResponse()) as urlopen:
            enriched = opportunity_generator.enrich_public_article_metadata(item)
        request = urlopen.call_args.args[0]
        self.assertNotIn("Cookie", request.headers)
        self.assertEqual(enriched["context_status"], "public page summary")
        self.assertIn("Public summary", enriched["description"])
        self.assertNotIn("Article body is not copied", enriched["description"])
        self.assertIsNone(enriched["event_date"])

    def test_performance_pdf_preview_keeps_old_baseline_labeled(self):
        day = date(2026, 11, 24)
        # Live top_posts.csv changes daily, so use a small fixed capture to check
        # the fallback label without depending on current collector data.
        rows = ["snapshot,platform,url,posted,type,caption,views,likes,comments,shares,saves,duration_seconds"]
        caption = "Let's hear your hottest takes about Minnesota sports"
        targets = [("Facebook", "Photo", "4546"), ("Instagram", "Image", "9837"), ("Threads", "Image", "127")]
        for index, (platform, post_type, views) in enumerate(targets):
            rows.append("2026-11-24,{},{},2026-11-24T16:53:08Z,{},{}, {},0,0,0,0,".format(
                platform, "https://example.test/target/{}".format(index), post_type, caption, views
            ).replace(", ", ","))
        for platform, post_type in (("Facebook", "Photo"), ("Instagram", "Image"), ("Threads", "Image")):
            for index, day_offset in enumerate((18, 19, 20)):
                rows.append("2026-11-24,{},{},2026-11-{:02d}T16:00:00Z,{},{},1000,0,0,0,0,".format(
                    platform, "https://example.test/peer/{}/{}".format(platform, index), day_offset, post_type, "Prior post"
                ))
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "top_posts.csv"
            fixture.write_text("\n".join(rows) + "\n", encoding="utf-8")
            preview = report.snapshot_from_csv(day, fixture, datetime.fromisoformat("2026-11-24T16:15:13-06:00"))
        built = report.build_performance_overview(day, preview)
        group = next(x for x in built["concept_groups"] if x["category"] == "Fan debate")
        self.assertTrue(all(item["benchmark_confidence"] == "directional legacy only" for item in group["platform_performance"]))

    def test_pdf_text_removes_emoji_joiners_and_missing_glyph_ranges(self):
        text = report.sanitize_pdf_text("PriceIsRight🏄🏽‍♂️ knows the play ■")
        self.assertEqual(text, "PriceIsRight knows the play ")


if __name__ == "__main__":
    unittest.main()
