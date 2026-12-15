import importlib.util
import json
import sys
import tempfile
import types
import unittest
from datetime import date
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]

# This test covers CSV/report data, not PDF layout. The local environment may
# not include reportlab, which GitHub Actions installs for actual PDF builds.
try:
    import reportlab  # noqa: F401
except ModuleNotFoundError:
    package = types.ModuleType("reportlab")
    package.__path__ = []
    lib = types.ModuleType("reportlab.lib")
    lib.__path__ = []
    colors = types.ModuleType("reportlab.lib.colors")
    colors.HexColor = lambda value: value
    colors.white = "white"
    enums = types.ModuleType("reportlab.lib.enums")
    enums.TA_LEFT = 0
    enums.TA_RIGHT = 1
    pagesizes = types.ModuleType("reportlab.lib.pagesizes")
    pagesizes.letter = (612, 792)
    styles = types.ModuleType("reportlab.lib.styles")
    styles.ParagraphStyle = object
    styles.getSampleStyleSheet = lambda: None
    units = types.ModuleType("reportlab.lib.units")
    units.inch = 72
    pdfbase = types.ModuleType("reportlab.pdfbase")
    pdfbase.__path__ = []
    metrics = types.ModuleType("reportlab.pdfbase.pdfmetrics")
    metrics.stringWidth = lambda *args: 0
    platypus = types.ModuleType("reportlab.platypus")
    platypus.Flowable = type("Flowable", (), {})
    for name in ("HRFlowable", "Image", "Paragraph", "SimpleDocTemplate", "Spacer", "Table", "TableStyle", "PageBreak"):
        setattr(platypus, name, type(name, (), {}))
    sys.modules.update({
        "reportlab": package, "reportlab.lib": lib,
        "reportlab.lib.colors": colors, "reportlab.lib.enums": enums,
        "reportlab.lib.pagesizes": pagesizes, "reportlab.lib.styles": styles,
        "reportlab.lib.units": units, "reportlab.pdfbase": pdfbase,
        "reportlab.pdfbase.pdfmetrics": metrics, "reportlab.platypus": platypus,
    })

SPEC = importlib.util.spec_from_file_location(
    "weekly_report", ROOT / "scripts" / "generate_weekly_analytics_report.py"
)
report = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(report)


class WeeklyReportXCoverageTests(unittest.TestCase):
    def test_follower_window_uses_completed_reporting_week_not_partial_report_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_root = Path(tmp)
            (data_root / "followers.csv").write_text(
                "date,account,platform,followers\n"
                "2026-12-04,10K Takes,TikTok,93000\n"
                "2026-12-04,10K Takes,X/Twitter,46000\n"
                "2026-12-11,10K Takes,TikTok,93500\n"
                "2026-12-11,10K Takes,X/Twitter,46100\n"
                "2026-12-12,10K Takes,X/Twitter,46200\n",
                encoding="utf-8",
            )
            with mock.patch.object(report, "ROOT", data_root), \
                 mock.patch.object(report, "top_posts_for_week", return_value=[]), \
                 mock.patch.object(report, "weekly_rolling_metrics", return_value={"platforms": []}):
                result = report.build_report(date(2026, 12, 12))

        self.assertEqual(result["follower_window"], {"start": "2026-12-04", "end": "2026-12-11"})
        self.assertEqual(result["main_followers"]["platforms"]["TikTok"]["gained"], 500)
        self.assertEqual(result["main_followers"]["platforms"]["X/Twitter"]["gained"], 100)

    def test_top_posts_use_five_distinct_captions_across_platforms(self):
        with tempfile.TemporaryDirectory() as tmp:
            snapshot_dir = Path(tmp)
            posts = [
                ("Facebook", "Bro thinks he's on the team #skol #nfl", 900, "facebook.com/1"),
                ("Instagram", "Bro thinks he’s on the team #skol #nfl", 850, "instagram.com/1"),
                ("Facebook", "Asking Nick what he likes about Minnesota #wild", 800, "facebook.com/2"),
                ("Instagram", "Asking Nick what he likes about Minnesota #mnwild", 750, "instagram.com/2"),
                ("YouTube", "This Vikings QB graphic", 700, "youtube.com/1"),
                ("TikTok", "The Wild won in overtime", 600, "tiktok.com/1"),
                ("Threads", "A new Minnesota sports milestone", 500, "threads.net/1"),
            ]
            (snapshot_dir / "2026-12-04.json").write_text(json.dumps({
                "snapshot_date": "2026-12-04",
                "posts": [{"platform": platform, "caption": caption, "views": views,
                           "url": "https://" + url, "posted_at": "2026-12-01T18:00:00Z",
                           "format": "Post"}
                          for platform, caption, views, url in posts],
            }))
            with mock.patch.object(report, "SNAPSHOTS", snapshot_dir):
                top = report.top_posts_for_week(date(2026, 11, 27), date(2026, 12, 4))

        self.assertEqual(len(top), 5)
        self.assertEqual([item["exposure"] for item in top], [900, 800, 700, 600, 500])
        self.assertNotIn("wording_keys", top[0])

    def test_platform_specific_mentions_do_not_repeat_the_same_post(self):
        facebook = "There's two types of influencers in the Wild Marissa Voss Jack Leverentz #minnesota #nhl"
        instagram = "There's two types of influencers in the Wild @voss11 @bossman_10k #nhl #minnesota"
        self.assertTrue(report.post_wording_keys(facebook) & report.post_wording_keys(instagram))

    def test_latest_x_counts_remain_available_when_weekly_baseline_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_root = Path(tmp)
            (data_root / "followers.csv").write_text(
                "date,account,platform,followers\n"
                "2026-11-13,10K Takes,X/Twitter,45000\n"
                "2026-11-27,10K Takes,X/Twitter,46356\n"
                "2026-11-27,Wild Takes,X/Twitter,8517\n"
                "2026-11-28,10K Takes,X/Twitter,99999\n"
                "2026-11-27,10K Takes,Facebook,60000\n",
                encoding="utf-8",
            )
            with mock.patch.object(report, "ROOT", data_root), \
                 mock.patch.object(report, "top_posts_for_week", return_value=[]), \
                 mock.patch.object(report, "weekly_rolling_metrics", return_value={"platforms": []}):
                result = report.build_report(date(2026, 11, 27))

        # The report must not invent a seven-day delta without a Nov 20 baseline.
        self.assertIsNone(result["main_followers"]["platforms"]["X/Twitter"]["gained"])
        # It can still display the verified latest saved counts and capture dates.
        self.assertEqual(result["latest_x_followers"]["10K Takes"],
                         {"followers": 46356, "date": "2026-11-27"})
        self.assertEqual(result["latest_x_followers"]["Wild Takes"],
                         {"followers": 8517, "date": "2026-11-27"})
        self.assertNotIn("2026-11-28", [item["date"] for item in result["latest_x_followers"].values()])
        json.dumps(result)  # The added data remains safe for the saved report JSON.


if __name__ == "__main__":
    unittest.main()
