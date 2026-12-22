import csv
import tempfile
import unittest
from pathlib import Path

from scripts.import_tiktok_studio_overview import merge, read_export


class TikTokStudioImportTests(unittest.TestCase):
    def test_reads_daily_values_and_rejects_conflicting_existing_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Overview.csv"
            with path.open("w", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(["Date", "Video Views", "Profile Views", "Likes", "Comments", "Shares"])
                writer.writerow(["December 1", "1,200", "30", "10", "2", "3"])
            rows = read_export(path, 2026)
        self.assertEqual(rows, [["2026-12-01", "10K Takes", "TikTok", "views_daily", "1200"],
                                ["2026-12-01", "10K Takes", "TikTok", "engagements_daily", "15"]])
        merged, additions = merge(rows, rows)
        self.assertEqual(additions, 0)
        self.assertEqual(merged, sorted(rows))
        with self.assertRaisesRegex(ValueError, "differs"):
            merge([["2026-12-01", "10K Takes", "TikTok", "views_daily", "999"]], rows)

    def test_duplicate_dates_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Overview.csv"
            with path.open("w", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(["Date", "Video Views", "Profile Views", "Likes", "Comments", "Shares"])
                writer.writerows([["December 1", "1", "0", "0", "0", "0"]] * 2)
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                read_export(path, 2026)


if __name__ == "__main__":
    unittest.main()
