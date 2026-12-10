"""Provider response and date-boundary checks for monthly collection."""
import csv
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import collect_facebook_metrics as facebook
import collect_instagram_metrics as instagram
import collect_threads as threads


class Response:
    def __init__(self, payload):
        self.data = io.BytesIO(json.dumps(payload).encode())

    def __enter__(self):
        return self.data

    def __exit__(self, *_):
        self.data.close()


class MonthlyCollectionTests(unittest.TestCase):
    def test_facebook_dated_values_are_exclusive_and_save_idempotently(self):
        self.assertNotIn("impressions_7d", facebook.METRICS)
        payload = {"data": [{"name": "page_media_view", "values": [
            {"value": 11, "end_time": "2026-12-08T06:00:00+0000"},
            {"value": 14, "end_time": "2026-12-09T06:00:00+0000"},
            {"value": 2, "end_time": "2026-12-10T06:00:00+0000"},
        ]}]}
        with patch.object(facebook.urllib.request, "urlopen", return_value=Response(payload)) as call:
            daily = facebook.week_series("page", "token", "page_media_view", date(2026, 12, 9))
        self.assertEqual(daily, [("2026-12-07", 11), ("2026-12-08", 14)])
        self.assertIn("until=2026-12-09", call.call_args.args[0].full_url)
        with tempfile.TemporaryDirectory() as tmp, patch.object(facebook, "OUT", str(Path(tmp) / "metrics.csv")):
            row = ["2026-12-08", "10K Takes", "Facebook", "views_daily", "14"]
            facebook.save([row])
            facebook.save([row])
            with open(facebook.OUT, newline="") as source:
                self.assertEqual(list(csv.reader(source)), [facebook.HEADER, row])

    def test_instagram_requests_one_total_per_completed_day(self):
        payload = {"data": [{"name": "views", "total_value": {"value": 7}}]}
        with patch.object(instagram.urllib.request, "urlopen", side_effect=lambda *_args, **_kwargs: Response(payload)) as call:
            daily = instagram.completed_daily("ig", "token", "views", date(2026, 12, 9))
        self.assertEqual(daily, [(day.isoformat(), 7) for day in
                                 [date(2026, 12, n) for n in range(2, 9)]])
        self.assertEqual(call.call_count, 7)
        first_url = call.call_args_list[0].args[0].full_url
        last_url = call.call_args_list[-1].args[0].full_url
        self.assertIn("metric_type=total_value", first_url)
        self.assertIn("since=2026-12-02", first_url)
        self.assertIn("until=2026-12-03", first_url)
        self.assertIn("since=2026-12-08", last_url)
        self.assertIn("until=2026-12-09", last_url)

    def test_instagram_rejects_missing_day_total(self):
        payload = {"data": [{"name": "views", "total_value": {}}]}
        with patch.object(instagram.urllib.request, "urlopen", return_value=Response(payload)):
            with self.assertRaisesRegex(RuntimeError, "no numeric total"):
                instagram.completed_daily("ig", "token", "views", date(2026, 12, 9))

    def test_threads_day_range_observes_daylight_saving_boundary(self):
        def get(_path, params, _token):
            return {"data": [{"name": params["metric"], "total_value": {"value": 2}}]}

        with patch.object(threads, "get", side_effect=get) as call:
            day, views, engagements = threads.completed_day_metrics("token", date(2026, 3, 9))
        self.assertEqual((day, views, engagements), ("2026-03-08", 2, 8))
        args = call.call_args_list[0].args[1]
        self.assertEqual(args["until"] - args["since"], 23 * 3600)

    def test_threads_selects_completed_pacific_day_from_multiple_views_points(self):
        def get(_path, params, _token):
            if params["metric"] == "views":
                return {"data": [{"name": "views", "values": [
                    {"value": 7, "end_time": "2026-12-09T08:00:00+0000"},
                    {"value": 11, "end_time": "2026-12-10T08:00:00+0000"},
                ]}]}
            return {"data": [{"name": params["metric"], "total_value": {"value": 2}}]}

        with patch.object(threads, "get", side_effect=get):
            result = threads.completed_day_metrics("token", date(2026, 12, 10))
        self.assertEqual(result, ("2026-12-09", 11, 8))
        rows = [["2026-12-08", "10K Takes", "Threads", name, "1"]
                for name in ("views_daily", "engagements_daily")]
        missing = threads.missing_completed_days(date(2026, 12, 10), rows)
        self.assertNotIn(date(2026, 12, 8), missing)
        self.assertIn(date(2026, 12, 9), missing)


if __name__ == "__main__":
    unittest.main()
