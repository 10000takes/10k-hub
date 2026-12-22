import importlib.util
import io
import os
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, main, mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "refresh_threads_tokens.py"
SPEC = importlib.util.spec_from_file_location("refresh_threads_tokens", SCRIPT)
rotation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rotation)


class ThreadsRotationTests(TestCase):
    def env(self):
        values = {"GH_TOKEN": "github-credential", "GITHUB_REPOSITORY": rotation.REPOSITORY}
        values.update({secret: "old-" + username
                       for username, secret in rotation.ACCOUNTS.values()})
        return values

    def identity(self, token):
        username = token.removeprefix("old-").removeprefix("new-")
        return "id-" + username, username

    def test_refreshes_each_account_and_never_logs_tokens(self):
        output = io.StringIO()
        with mock.patch.dict(os.environ, self.env(), clear=True), \
             mock.patch("sys.argv", ["refresh_threads_tokens.py"]), \
             mock.patch.object(rotation, "account_identity", side_effect=self.identity), \
             mock.patch.object(rotation, "refresh",
                               side_effect=lambda old: (old.replace("old-", "new-"), 60 * 86400)), \
             mock.patch.object(rotation, "gh", return_value="key-id") as gh, \
             redirect_stdout(output):
            rotation.main()
        writes = [call for call in gh.call_args_list if call.args[0:2] == ("secret", "set")]
        self.assertEqual(len(writes), 6)
        self.assertEqual({call.args[2] for call in writes},
                         {secret for _, secret in rotation.ACCOUNTS.values()})
        self.assertNotIn("old-", output.getvalue())
        self.assertNotIn("new-", output.getvalue())

    def test_check_only_verifies_without_refresh_or_write(self):
        with mock.patch.dict(os.environ, self.env(), clear=True), \
             mock.patch("sys.argv", ["refresh_threads_tokens.py", "--check-only"]), \
             mock.patch.object(rotation, "account_identity", side_effect=self.identity), \
             mock.patch.object(rotation, "refresh") as refresh, \
             mock.patch.object(rotation, "gh", return_value="key-id") as gh, \
             redirect_stdout(io.StringIO()):
            rotation.main()
        refresh.assert_not_called()
        self.assertEqual(gh.call_count, 1)

    def test_rejects_wrong_account_and_continues_other_rotations(self):
        def identity(token):
            if token == "new-wildtakes10k":
                return "wrong-id", "wrong-account"
            return self.identity(token)

        with mock.patch.dict(os.environ, self.env(), clear=True), \
             mock.patch("sys.argv", ["refresh_threads_tokens.py"]), \
             mock.patch.object(rotation, "account_identity", side_effect=identity), \
             mock.patch.object(rotation, "refresh",
                               side_effect=lambda old: (old.replace("old-", "new-"), 60 * 86400)), \
             mock.patch.object(rotation, "gh", return_value="key-id") as gh, \
             redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                rotation.main()
        self.assertIn("Wild Takes", str(error.exception))
        writes = [call.args[2] for call in gh.call_args_list if call.args[0:2] == ("secret", "set")]
        self.assertNotIn("THREADS_ACCESS_TOKEN_WILD_TAKES", writes)
        self.assertEqual(len(writes), 5)


if __name__ == "__main__":
    main()
