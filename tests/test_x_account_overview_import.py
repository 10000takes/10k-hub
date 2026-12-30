import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path

from scripts.import_x_account_overview import SOURCE_HEADER, merge, read_export


class XOverviewImportTest(unittest.TestCase):
    def export(self, rows):
        temp = tempfile.TemporaryDirectory()
        path = Path(temp.name) / "overview.csv"
        with path.open("w", newline="") as target:
            writer = csv.writer(target)
            writer.writerow(SOURCE_HEADER)
            for day, impressions, engagements in rows:
                values = {field: "0" for field in SOURCE_HEADER}
                values.update(Date=day, Impressions=impressions, Engagements=engagements)
                writer.writerow([values[field] for field in SOURCE_HEADER])
        self.addCleanup(temp.cleanup)
        return path

    def test_maps_account_impressions_and_excludes_partial_day(self):
        path = self.export([("Tue, Dec 29, 2026", "50,593", "903"),
                            ("Wed, Dec 30, 2026", "61,180", "878")])
        rows, excluded = read_export(path, date(2026, 12, 29))
        self.assertEqual(excluded, ["2026-12-30"])
        self.assertEqual(rows, [
            ["2026-12-29", "10K Takes", "X/Twitter", "impressions_daily", "50593"],
            ["2026-12-29", "10K Takes", "X/Twitter", "views_daily", "50593"],
            ["2026-12-29", "10K Takes", "X/Twitter", "engagements_daily", "903"],
        ])

    def test_conflicting_existing_value_is_rejected(self):
        row = ["2026-12-29", "10K Takes", "X/Twitter", "views_daily", "12"]
        self.assertEqual(merge([row], [row])[1], 0)
        with self.assertRaisesRegex(ValueError, "differs"):
            merge([row], [row[:-1] + ["13"]])

    def test_duplicate_date_is_rejected(self):
        path = self.export([("Tue, Dec 29, 2026", "1", "2"),
                            ("Tue, Dec 29, 2026", "1", "2")])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            read_export(path, date(2026, 12, 29))


if __name__ == "__main__":
    unittest.main()
