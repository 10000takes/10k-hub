import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import collect_youtube_daily_analytics as youtube


class YouTubeDailyTests(unittest.TestCase):
    def test_daily_report_query_uses_owned_channel_and_pacific_dates(self):
        response = {"columnHeaders": [{"name": name} for name in ["day", *youtube.METRICS]],
                    "rows": [["2026-12-07", 10, 2, 1, 3, 1]]}
        with patch.object(youtube, "request_json", return_value=response) as call:
            rows = youtube.fetch_report("access-token", "UC123", date(2026, 12, 1), date(2026, 12, 8))
        self.assertEqual(rows, response["rows"])
        url = call.call_args.args[0]
        self.assertIn("ids=channel%3D%3DUC123", url)
        self.assertIn("dimensions=day", url)
        self.assertIn("endDate=2026-12-08", url)
        self.assertEqual(call.call_args.kwargs["headers"], {"Authorization": "Bearer access-token"})

    def test_parse_and_merge_real_daily_values_without_duplicates(self):
        start, end = date(2026, 12, 1), date(2026, 12, 8)
        new = youtube.parse_rows([["2026-12-07", 10, 2, 1, 3, 1],
                                  ["2026-12-08", 5, 0, 1, 0, 2]], start, end)
        self.assertEqual(new[0][-2:], ["views_daily", "10"])
        self.assertEqual(new[1][-2:], ["engagements_daily", "3"])
        self.assertEqual(new[2][-2:], ["followers_gained_daily", "2"])
        self.assertEqual(new[-1][-1], "-2")
        with tempfile.TemporaryDirectory() as tmp, patch.object(youtube, "OUT", Path(tmp) / "metrics.csv"):
            prior = [["2026-12-07", "10K Takes", "YouTube", "views_daily", "8"],
                     ["2026-12-07", "10K Takes", "Facebook", "views_daily", "20"]]
            youtube.save(new, prior)
            youtube.save(new, youtube.existing_rows())
            with youtube.OUT.open(newline="") as source:
                saved = list(csv.reader(source))
        self.assertEqual(len(saved), len(new) + 2)
        self.assertIn(["2026-12-07", "10K Takes", "Facebook", "views_daily", "20"], saved)

    def test_missing_days_are_not_filled_and_duplicate_dates_rejected(self):
        start, end = date(2026, 12, 1), date(2026, 12, 8)
        self.assertEqual(youtube.parse_rows([], start, end), [])
        with self.assertRaisesRegex(RuntimeError, "duplicate"):
            youtube.parse_rows([["2026-12-07", 1, 1, 1, 1, 1]] * 2, start, end)

    def test_signed_daily_corrections_are_preserved_and_malformed_values_rejected(self):
        day = date(2026, 5, 29)
        rows = youtube.parse_rows([["2026-05-29", -2, -1, 0, 0, 3]], day, day)
        self.assertEqual([row[-1] for row in rows], ["-2", "-1", "-3"])
        with self.assertRaisesRegex(RuntimeError, "likes count on 2026-05-29"):
            youtube.parse_rows([["2026-05-29", 1, None, 0, 0, 0]], day, day)
        with self.assertRaisesRegex(RuntimeError, "views count on 2026-05-29"):
            youtube.parse_rows([["2026-05-29", float("nan"), 0, 0, 0, 0]], day, day)

    def test_incremental_refresh_revisits_recent_two_weeks(self):
        rows = [["2026-12-07", "10K Takes", "YouTube", "views_daily", "1"]]
        self.assertEqual(youtube.start_date(rows, date(2026, 12, 8)), date(2026, 11, 23))


if __name__ == "__main__":
    unittest.main()
