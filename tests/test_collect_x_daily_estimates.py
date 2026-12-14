import importlib.util
import unittest
from pathlib import Path


SPEC = importlib.util.spec_from_file_location("x_estimates", Path(__file__).resolve().parents[1] / "collect_x_daily_estimates.py")
x = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(x)


def post(post_id, created, impressions, likes, replies=0, reposts=0, quotes=0):
    return {"id": post_id, "created_at": created, "public_metrics": {
        "impression_count": impressions, "like_count": likes, "reply_count": replies,
        "retweet_count": reposts, "quote_count": quotes}}


class EstimateTests(unittest.TestCase):
    def test_overlapping_new_and_missing_posts(self):
        prior = x.snapshot_posts([post("1", "2026-12-01T00:00:00Z", 100, 5),
                                  post("2", "2026-12-01T00:00:00Z", 40, 2)],
                                 "2026-12-13", "2026-12-13T12:00:00Z")
        current = x.snapshot_posts([post("1", "2026-12-01T00:00:00Z", 130, 8),
                                    post("3", "2026-12-14T10:00:00Z", 20, 1),
                                    post("4", "2026-12-02T00:00:00Z", 500, 10)],
                                   "2026-12-14", "2026-12-14T12:00:00Z")
        result = x.estimate(prior, current)
        self.assertEqual(result["impressions_estimate"], 50)
        self.assertEqual(result["engagements_estimate"], 4)
        self.assertEqual(result["posts_covered"], 2)
        self.assertEqual(result["new_posts"], 1)
        self.assertEqual(result["posts_missing"], 1)

    def test_missing_impressions_and_counter_reset_are_omitted(self):
        prior = x.snapshot_posts([post("1", "2026-12-01T00:00:00Z", 100, 5)],
                                 "2026-12-13", "2026-12-13T12:00:00Z")
        current = x.snapshot_posts([post("1", "2026-12-01T00:00:00Z", None, 3)],
                                   "2026-12-14", "2026-12-14T12:00:00Z")
        result = x.estimate(prior, current)
        self.assertEqual(result["impressions_estimate"], 0)
        self.assertEqual(result["engagements_estimate"], 0)
        self.assertEqual(result["posts_without_impressions"], 1)
        self.assertEqual(result["counter_resets"], 1)


if __name__ == "__main__":
    unittest.main()
