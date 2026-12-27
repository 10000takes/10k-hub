import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import collect_tiktok_daily_analytics as tiktok


class TikTokDailyAnalyticsTests(unittest.TestCase):
    def test_account_request_uses_dates_and_business_id(self):
        with patch.object(tiktok, "request_json", return_value={"code": 0, "data": {"metrics": []}}) as call:
            tiktok.fetch_insights("access", "owned-id", date(2026, 12, 1), date(2026, 12, 20))
        self.assertIn("business_id=owned-id", call.call_args.args[0])
        self.assertIn("start_date=2026-12-01", call.call_args.args[0])
        self.assertEqual(call.call_args.kwargs["headers"], {"Access-Token": "access"})

    def test_missing_metrics_stay_missing_and_saved_values_replace_old_values(self):
        start, end = date(2026, 12, 1), date(2026, 12, 3)
        data = {"metrics": [
            {"date": "2026-12-01", "video_views": 100, "likes": 3, "comments": 2, "shares": 1},
            {"date": "2026-12-02", "video_views": 0, "likes": 1},
        ]}
        rows = tiktok.parse_rows(data, start, end)
        self.assertEqual(rows, [
            ["2026-12-01", "10K Takes", "TikTok", "views_daily", "100"],
            ["2026-12-01", "10K Takes", "TikTok", "engagements_daily", "6"],
            ["2026-12-02", "10K Takes", "TikTok", "views_daily", "0"],
        ])
        with tempfile.TemporaryDirectory() as tmp, patch.object(tiktok, "OUT", Path(tmp) / "metrics.csv"):
            prior = [["2026-12-01", "10K Takes", "TikTok", "views_daily", "80"],
                     ["2026-12-01", "10K Takes", "Facebook", "views_daily", "20"]]
            tiktok.save(rows, prior)
            tiktok.save(rows, tiktok.existing_rows())
            with tiktok.OUT.open(newline="") as source:
                saved = list(csv.reader(source))
        self.assertEqual(len(saved), 5)
        self.assertIn(["2026-12-01", "10K Takes", "Facebook", "views_daily", "20"], saved)

    def test_rejects_duplicate_dates_and_invalid_counts(self):
        day = date(2026, 12, 1)
        with self.assertRaisesRegex(RuntimeError, "duplicate"):
            tiktok.parse_rows({"metrics": [{"date": "2026-12-01"}] * 2}, day, day)
        with self.assertRaisesRegex(RuntimeError, "Invalid TikTok video_views"):
            tiktok.parse_rows({"metrics": [{"date": "2026-12-01", "video_views": True}]}, day, day)

    def test_window_rechecks_recent_days_and_respects_lookback(self):
        prior = [["2026-12-19", "10K Takes", "TikTok", "views_daily", "1"]]
        self.assertEqual(tiktok.collection_window(prior, date(2026, 12, 22)),
                         (date(2026, 12, 5), date(2026, 12, 20)))
        self.assertEqual(tiktok.collection_window([], date(2026, 12, 22)),
                         (date(2026, 10, 24), date(2026, 12, 20)))


if __name__ == "__main__":
    unittest.main()
