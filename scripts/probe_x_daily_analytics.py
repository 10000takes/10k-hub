#!/usr/bin/env python3
"""Check one owned X post's daily analytics without changing dashboard data.

Usage: python3 scripts/probe_x_daily_analytics.py CLIENT_ID POST_ID YYYY-MM-DD
Reads the private refresh token saved by authorize_x_analytics.py. The client ID
is public, but the token and API response are never printed in full.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path


TOKEN_FILE = Path.home() / ".config" / "10k-hub" / "x-analytics-refresh-token"
TOKEN_URL = "https://api.x.com/2/oauth2/token"
ANALYTICS_URL = "https://api.x.com/2/tweets/analytics"


def request_json(request, label):
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        try:
            payload = json.loads(error.read(4096))
        except (ValueError, UnicodeDecodeError):
            payload = {}
        problems = payload.get("errors") or [payload]
        details = []
        for problem in problems[:2]:
            if not isinstance(problem, dict):
                continue
            for key in ("title", "type", "reason", "detail", "message"):
                value = problem.get(key)
                if isinstance(value, str) and value:
                    # Show structured diagnostics, never arbitrary response bodies or credentials.
                    value = re.sub(r"[A-Za-z0-9_=-]{40,}", "[redacted]", value)
                    details.append("{}={}".format(key, value[:240]))
        suffix = "; ".join(details) if details else "no structured error details"
        raise RuntimeError("{} returned HTTP {}: {}".format(label, error.code, suffix)) from None
    except urllib.error.URLError as error:
        raise RuntimeError("{} could not reach X: {}".format(label, error.reason)) from None


def replace_refresh_token(value):
    """Persist a rotated token without printing it or loosening file permissions."""
    candidate = TOKEN_FILE.with_name(TOKEN_FILE.name + ".new")
    fd = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(value + "\n")
        os.replace(candidate, TOKEN_FILE)
    finally:
        if candidate.exists():
            candidate.unlink()


def probe(client_id, post_id, day_text):
    if not client_id or any(ch.isspace() for ch in client_id):
        raise ValueError("Provide the OAuth 2.0 Client ID from Keys and Tokens")
    if not re.fullmatch(r"[0-9]{1,19}", post_id):
        raise ValueError("POST_ID must be the numeric ID from an @10K_Takes post URL")
    day = date.fromisoformat(day_text)
    if day >= date.today():
        raise ValueError("Choose a completed UTC day")
    refresh_token = TOKEN_FILE.read_text(encoding="utf-8").strip()
    if not refresh_token:
        raise RuntimeError("The saved X refresh token file is empty")

    body = urllib.parse.urlencode({
        "grant_type": "refresh_token", "refresh_token": refresh_token,
        "client_id": client_id}).encode()
    token = request_json(urllib.request.Request(TOKEN_URL, data=body,
                         headers={"Content-Type": "application/x-www-form-urlencoded"}),
                         "X token refresh")
    access_token = token.get("access_token")
    if not access_token:
        raise RuntimeError("X did not return an access token")
    if token.get("refresh_token") and token["refresh_token"] != refresh_token:
        replace_refresh_token(token["refresh_token"])

    params = urllib.parse.urlencode({
        "ids": post_id,
        "start_time": day.strftime("%Y-%m-%dT00:00:00Z"),
        "end_time": (day + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z"),
        "granularity": "daily", "analytics.fields": "timestamped_metrics"})
    req = urllib.request.Request(ANALYTICS_URL + "?" + params,
                                 headers={"Authorization": "Bearer " + access_token})
    payload = request_json(req, "X Post Analytics")
    posts = payload.get("data") or []
    if payload.get("errors") or len(posts) != 1 or str(posts[0].get("id")) != post_id:
        raise RuntimeError("X did not return exactly one analytics result for the requested post")
    buckets = posts[0].get("timestamped_metrics") or []
    if not buckets:
        raise RuntimeError("X returned the post but no daily analytics bucket")
    metrics = buckets[0].get("metrics") or {}
    fields = ("impressions", "engagements", "media_views")
    if not any(metrics.get(name) is not None for name in fields):
        raise RuntimeError("X returned a bucket without the expected daily metrics")
    print("X daily analytics available for @10K_Takes post {} on {} UTC".format(post_id, day_text))
    for name in fields:
        print("{}: {}".format(name, metrics.get(name, "not returned")))
    print("No dashboard data was changed.")


if __name__ == "__main__":
    try:
        if len(sys.argv) != 4:
            raise ValueError("Usage: python3 scripts/probe_x_daily_analytics.py CLIENT_ID POST_ID YYYY-MM-DD")
        probe(*sys.argv[1:])
    except (OSError, KeyError, TypeError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
