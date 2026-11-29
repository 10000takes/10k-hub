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
