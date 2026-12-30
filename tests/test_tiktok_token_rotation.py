import unittest
from unittest.mock import patch

from scripts.tiktok_display_token_rotation import require_rotation_writer, save_rotated_token
from collect_tiktok import check_token_lifetime
from tiktok_setup import SCOPES


class TikTokTokenRotationTests(unittest.TestCase):
    def test_reauthorization_keeps_video_metrics_scope(self):
        self.assertIn("video.list", SCOPES.split(","))

    def test_preflight_blocks_refresh_without_persistence(self):
        with patch.dict("os.environ", {"GITHUB_REPOSITORY": "", "TIKTOK_DISPLAY_SECRET_ROTATION_TOKEN": ""}):
            with self.assertRaisesRegex(RuntimeError, "refresh paused"):
                require_rotation_writer()

    @patch("scripts.tiktok_display_token_rotation.subprocess.run")
    @patch("scripts.tiktok_display_token_rotation.shutil.which", return_value="/usr/bin/gh")
    def test_preflight_checks_secret_writer_access(self, which, run):
        run.return_value.returncode = 0
        run.return_value.stdout = "key-id\n"
        with patch.dict("os.environ", {"GITHUB_REPOSITORY": "org/repo",
                                    "TIKTOK_DISPLAY_SECRET_ROTATION_TOKEN": "writer"}):
            self.assertEqual(require_rotation_writer(), ("org/repo", "writer"))
        self.assertEqual(run.call_args.args[0],
                         ["gh", "api", "repos/org/repo/actions/secrets/public-key", "--jq", ".key_id"])

    @patch("scripts.tiktok_display_token_rotation.subprocess.run")
    def test_new_token_is_written_as_secret_input(self, run):
        run.return_value.returncode = 0
        save_rotated_token("TIKTOK_REFRESH_TOKEN_10K_TAKES", "old",
                           {"refresh_token": "replacement"}, "org/repo", "writer")
        self.assertEqual(run.call_args.kwargs["input"], "replacement")
        self.assertEqual(run.call_args.args[0],
                         ["gh", "secret", "set", "TIKTOK_REFRESH_TOKEN_10K_TAKES", "--repo", "org/repo"])

    @patch("scripts.tiktok_display_token_rotation.time.sleep")
    @patch("scripts.tiktok_display_token_rotation.subprocess.run")
    def test_failed_write_blocks_collection(self, run, sleep):
        run.return_value.returncode = 1
        with self.assertRaisesRegex(RuntimeError, "Could not save"):
            save_rotated_token("TIKTOK_REFRESH_TOKEN_10K_TAKES", "old",
                               {"refresh_token": "replacement"}, "org/repo", "writer")
        self.assertEqual(run.call_count, 3)

    def test_lifetime_uses_response_value(self):
        with self.assertRaisesRegex(RuntimeError, "lifetime"):
            check_token_lifetime({"expires_in": 100})
        check_token_lifetime({"expires_in": 7200, "refresh_expires_in": 365 * 86400})


if __name__ == "__main__":
    unittest.main()
