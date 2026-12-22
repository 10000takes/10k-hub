#!/usr/bin/env python3
"""Renew the six Threads user tokens and replace their GitHub Actions secrets.

Run only from the trusted scheduled or manually dispatched workflow on main.
The workflow supplies a repository-scoped GH_TOKEN with Secrets write access.
Never print token values or pass them as command-line arguments.
"""

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request


REPOSITORY = "10000takes/10k-hub"
ACCOUNTS = {
    "10K Takes": ("10ktakes", "THREADS_ACCESS_TOKEN_10K_TAKES"),
    "Wild Takes": ("wildtakes10k", "THREADS_ACCESS_TOKEN_WILD_TAKES"),
    "10K Howls": ("10khowls", "THREADS_ACCESS_TOKEN_10K_HOWLS"),
    "State of Skol": ("stateofskol10k", "THREADS_ACCESS_TOKEN_STATE_OF_SKOL"),
    "The Underline": ("theunderline10k", "THREADS_ACCESS_TOKEN_THE_UNDERLINE"),
    "Captain's Patch": ("captainspatch", "THREADS_ACCESS_TOKEN_CAPTAINS_PATCH"),
}
MIN_LIFETIME_SECONDS = 45 * 86400


class RefreshError(Exception):
    pass


def threads_get(path, params):
    url = "https://graph.threads.net/" + path + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=25) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        # Provider error bodies can include credentials; never print them.
        raise RefreshError("Threads returned HTTP {}".format(error.code)) from None
    except (urllib.error.URLError, TimeoutError):
        raise RefreshError("Threads could not be reached") from None


def account_identity(token):
    data = threads_get("v1.0/me", {"fields": "id,username", "access_token": token})
    return str(data.get("id", "")), str(data.get("username", "")).casefold()


def refresh(token):
    data = threads_get("refresh_access_token", {
        "grant_type": "th_refresh_token", "access_token": token,
    })
    new_token = data.get("access_token")
    lifetime = data.get("expires_in")
    if not isinstance(new_token, str) or not new_token:
        raise RefreshError("Threads returned no replacement token")
    if not isinstance(lifetime, (int, float)) or lifetime < MIN_LIFETIME_SECONDS:
        raise RefreshError("Threads returned an unexpectedly short token lifetime")
    return new_token, int(lifetime)


def gh(*args, input_text=None):
    result = subprocess.run(
        ["gh", *args], input=input_text, text=True, capture_output=True, check=False,
    )
    if result.returncode:
        # gh errors may contain request details; keep workflow logs credential-free.
        raise RefreshError("GitHub secret operation failed (exit {})".format(result.returncode))
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true",
                        help="Verify permissions and account identities without renewing tokens")
    args = parser.parse_args()

    if os.environ.get("GITHUB_REPOSITORY") != REPOSITORY:
        sys.exit("::error::Unexpected repository; refusing to update secrets")
    if not os.environ.get("GH_TOKEN"):
        sys.exit("::error::Set THREADS_SECRET_ROTATION_TOKEN before enabling automatic refresh")
    try:
        gh("api", "repos/{}/actions/secrets/public-key".format(REPOSITORY), "--jq", ".key_id")
    except (OSError, RefreshError) as error:
        sys.exit("::error::Cannot access GitHub Actions secrets: {}".format(error))

    failed = []
    for account, (expected_username, secret_name) in ACCOUNTS.items():
        token = os.environ.get(secret_name, "").strip()
        try:
            if not token:
                raise RefreshError("GitHub Actions secret is empty")
            old_id, old_username = account_identity(token)
            if not old_id or old_username != expected_username:
                raise RefreshError("token belongs to a different Threads account")
            if args.check_only:
                print("Verified {} (@{})".format(account, expected_username))
                continue
            new_token, lifetime = refresh(token)
            new_id, new_username = account_identity(new_token)
            if (new_id, new_username) != (old_id, expected_username):
                raise RefreshError("replacement token belongs to a different Threads account")
            gh("secret", "set", secret_name, "--repo", REPOSITORY, input_text=new_token)
            print("Renewed {} (@{}); valid for about {} days".format(
                account, expected_username, lifetime // 86400))
        except (OSError, RefreshError) as error:
            failed.append(account)
            print("::error::{}: {}".format(account, error))

    if failed:
        sys.exit("Threads token check/refresh incomplete for: {}".format(", ".join(failed)))
    print("All six Threads tokens {}.".format("verified" if args.check_only else "renewed"))


if __name__ == "__main__":
    main()
