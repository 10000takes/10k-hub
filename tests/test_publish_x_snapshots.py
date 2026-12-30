import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.publish_x_snapshots import merge_file_rows


class PublishXSnapshotsTests(unittest.TestCase):
    def test_follower_merge_keeps_other_platforms_and_replaces_same_x_account(self):
        remote = [
            {"date": "2026-12-30", "account": "10K Takes", "platform": "Facebook", "followers": "60000"},
            {"date": "2026-12-30", "account": "10K Takes", "platform": "X/Twitter", "followers": "46890"},
        ]
        incoming = [
            {"date": "2026-12-30", "account": "10K Takes", "platform": "X/Twitter", "followers": "46897"},
            {"date": "2026-12-30", "account": "Wild Takes", "platform": "X/Twitter", "followers": "8562"},
        ]
        merged = merge_file_rows("followers.csv", remote, incoming, ("date", "account", "platform"))
        self.assertEqual(len(merged), 3)
        self.assertEqual(next(row["followers"] for row in merged if row["platform"] == "Facebook"), "60000")
        self.assertEqual(next(row["followers"] for row in merged if row["account"] == "10K Takes" and row["platform"] == "X/Twitter"), "46897")

    def test_same_day_post_capture_and_estimate_stay_together(self):
        prior = [{"date": "2026-12-30", "post_id": "1", "impressions": "100"}]
        later = [{"date": "2026-12-30", "post_id": "2", "impressions": "200"}]
        self.assertEqual(merge_file_rows("x_post_snapshots.csv", prior, later, ("date", "post_id")), prior)
        prior_estimate = [{"date": "2026-12-30", "impressions_estimate": "100"}]
        later_estimate = [{"date": "2026-12-30", "impressions_estimate": "200"}]
        self.assertEqual(merge_file_rows("x_daily_estimates.csv", prior_estimate, later_estimate, ("date",)), prior_estimate)

    def test_publish_rebases_data_without_dropping_concurrent_meta_snapshot(self):
        script = Path(__file__).resolve().parents[1] / "scripts/publish_x_snapshots.py"
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            remote, worker, other = (base / name for name in ("remote.git", "worker", "other"))

            def command(*args, cwd=None, env=None):
                return subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True, check=True)

            command("git", "init", "--bare", str(remote))
            command("git", "clone", str(remote), str(worker))
            command("git", "checkout", "-b", "main", cwd=worker)
            command("git", "config", "user.name", "Test", cwd=worker)
            command("git", "config", "user.email", "test@example.com", cwd=worker)
            (worker / "followers.csv").write_text("date,account,platform,followers\n", encoding="utf-8")
            command("git", "add", "followers.csv", cwd=worker)
            command("git", "commit", "-m", "base", cwd=worker)
            command("git", "push", "-u", "origin", "main", cwd=worker)

            command("git", "clone", "-b", "main", str(remote), str(other))
            command("git", "config", "user.name", "Test", cwd=other)
            command("git", "config", "user.email", "test@example.com", cwd=other)
            (other / "followers.csv").write_text(
                "date,account,platform,followers\n2026-12-30,10K Takes,Facebook,60000\n", encoding="utf-8"
            )
            command("git", "add", "followers.csv", cwd=other)
            command("git", "commit", "-m", "meta", cwd=other)
            command("git", "push", cwd=other)

            (worker / "followers.csv").write_text(
                "date,account,platform,followers\n2026-12-30,10K Takes,X/Twitter,46897\n", encoding="utf-8"
            )
            env = {**os.environ, "GITHUB_ACTIONS": "true"}
            command(sys.executable, str(script), "--date", "2026-12-30", cwd=worker, env=env)
            command("git", "pull", "--ff-only", cwd=other)
            result = (other / "followers.csv").read_text(encoding="utf-8")
            self.assertIn("2026-12-30,10K Takes,Facebook,60000", result)
            self.assertIn("2026-12-30,10K Takes,X/Twitter,46897", result)


if __name__ == "__main__":
    unittest.main()
