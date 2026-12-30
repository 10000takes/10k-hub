"""Persist TikTok Display API refresh-token rotation before using the access token."""

import os
import shutil
import subprocess
import time


def require_rotation_writer():
    """Refuse to consume a one-time token when its replacement cannot be saved."""
    repository = os.environ.get("GITHUB_REPOSITORY", "").strip()
    writer = os.environ.get("TIKTOK_DISPLAY_SECRET_ROTATION_TOKEN", "").strip()
    if not repository or not writer or not shutil.which("gh"):
        raise RuntimeError(
            "TikTok refresh paused: configure GITHUB_REPOSITORY, "
            "TIKTOK_DISPLAY_SECRET_ROTATION_TOKEN, and gh before collecting"
        )
    result = subprocess.run(
        ["gh", "api", "repos/{}/actions/secrets/public-key".format(repository), "--jq", ".key_id"],
        text=True, capture_output=True, check=False,
        env={**os.environ, "GH_TOKEN": writer},
    )
    if result.returncode or not result.stdout.strip():
        raise RuntimeError("TikTok refresh paused: GitHub secret-writing credential is unavailable")
    return repository, writer


def save_rotated_token(secret_name, old_token, response, repository, writer):
    replacement = response.get("refresh_token")
    if not isinstance(replacement, str) or not replacement:
        raise RuntimeError("TikTok refresh returned no replacement refresh token")
    if replacement == old_token:
        return
    for attempt in range(3):
        result = subprocess.run(
            ["gh", "secret", "set", secret_name, "--repo", repository],
            input=replacement, text=True, capture_output=True, check=False,
            env={**os.environ, "GH_TOKEN": writer},
        )
        if not result.returncode:
            return
        if attempt < 2:
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError("Could not save the renewed TikTok credential to GitHub Secrets")
