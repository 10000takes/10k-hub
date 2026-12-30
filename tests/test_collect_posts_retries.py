import io
import unittest
from unittest.mock import patch

import collect_posts
from campaign_common import automatic_posts


class SponsoredPostRetryTests(unittest.TestCase):
    def test_manual_post_is_not_sent_to_automatic_collector(self):
        posts = [{"url": "manual", "manual_entry": "true"},
                 {"url": "automatic", "manual_entry": "false"}]
        self.assertEqual(automatic_posts(posts), [posts[1]])

    @patch("collect_posts.time.sleep")
    @patch("collect_posts.urllib.request.urlopen")
    def test_timeout_retries_and_returns_response(self, urlopen, sleep):
        urlopen.side_effect = [TimeoutError(), io.BytesIO(b'{"data": []}')]
        self.assertEqual(collect_posts.fetch("https://example.test"), {"data": []})
        self.assertEqual(urlopen.call_count, 2)
        sleep.assert_called_once_with(2)

    @patch("collect_posts.time.sleep")
    @patch("collect_posts.urllib.request.urlopen", side_effect=TimeoutError())
    def test_exhausted_timeout_is_reported_without_traceback(self, urlopen, sleep):
        with self.assertRaisesRegex(RuntimeError, "timed out after 4 attempts"):
            collect_posts.fetch("https://example.test")
        self.assertEqual(urlopen.call_count, 4)

    def test_incomplete_instagram_account_is_reported(self):
        with patch.object(collect_posts, "ig_context", side_effect=RuntimeError("API request timed out")):
            with self.assertRaises(collect_posts.PartialCollectionError) as caught:
                collect_posts.instagram([{"account": "10K Takes", "url": "https://instagram.com/p/example"}])
        self.assertEqual(caught.exception.rows, [])

    def test_partial_rows_are_saved_before_failure_exit(self):
        rows = [["2026-12-30", "url", "views", "1"]]
        with patch.object(collect_posts, "JOBS", [("Instagram", lambda _: (_ for _ in ()).throw(
                collect_posts.PartialCollectionError("incomplete", rows)))]), \
             patch.object(collect_posts, "read_posts", return_value=[{"account": "10K Takes"}]), \
             patch.object(collect_posts, "save_post_metrics") as save:
            with self.assertRaises(SystemExit):
                collect_posts.main()
        save.assert_called_once_with(rows)


if __name__ == "__main__":
    unittest.main()
