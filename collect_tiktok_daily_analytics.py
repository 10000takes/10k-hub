#!/usr/bin/env python3
"""Collect dated @10ktakes account insights from TikTok for Business.

Uses Accounts API credentials, which are distinct from the Display API
credentials used by collect_tiktok.py. Reporting dates are UTC.
"""
import csv
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ACCOUNT = "10K Takes"
PLATFORM = "TikTok"
OUT = Path("metrics.csv")
HEADER = ["date", "account", "platform", "metric", "value"]
REFRESH_URL = "https://business-api.tiktok.com/open_api/v1.3/tt_user/oauth2/refresh_token/"
INSIGHTS_URL = "https://business-api.tiktok.com/open_api/v1.3/business/get/"
FIELDS = ["video_views", "likes", "comments", "shares"]


def request_json(url, *, body=None, headers=None):
    req = urllib.request.Request(url, data=body, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError("TikTok Accounts API returned HTTP {}".format(exc.code)) from None
    except urllib.error.URLError:
        raise RuntimeError("TikTok Accounts API could not be reached") from None


def successful(payload, operation):
    if not isinstance(payload, dict) or payload.get("code") not in (0, "0"):
        raise RuntimeError("TikTok {} failed (code {})".format(
            operation, payload.get("code") if isinstance(payload, dict) else "unknown"))
    data = payload.get("data")
    if not isinstance(data, dict):
        raise RuntimeError("TikTok {} returned no data".format(operation))
    return data


def renew(client_id, client_secret, refresh_token, business_id):
    body = json.dumps({"client_id": client_id, "client_secret": client_secret,
                       "grant_type": "refresh_token", "refresh_token": refresh_token}).encode()
    data = successful(request_json(REFRESH_URL, body=body,
                                  headers={"Content-Type": "application/json"}), "token renewal")
    if not data.get("access_token") or not data.get("refresh_token"):
        raise RuntimeError("TikTok token renewal returned incomplete credentials")
    if data.get("open_id") and data["open_id"] != business_id:
        raise RuntimeError("TikTok token belongs to a different account")
    return data["access_token"], data["refresh_token"]


def persist_rotated_token(token, repository, github_token):
    if not repository or not github_token:
        raise RuntimeError("GitHub secret rotation is not configured")
    result = subprocess.run(
        ["gh", "secret", "set", "TIKTOK_ACCOUNTS_REFRESH_TOKEN", "--repo", repository],
        input=token, text=True, capture_output=True, env={**os.environ, "GH_TOKEN": github_token},
        check=False)
    if result.returncode:
        raise RuntimeError("Could not save renewed TikTok credential to GitHub Secrets")


def fetch_insights(access_token, business_id, start, end):
    params = {"business_id": business_id, "start_date": start.isoformat(),
              "end_date": end.isoformat(), "fields": json.dumps(FIELDS, separators=(",", ":"))}
    url = INSIGHTS_URL + "?" + urllib.parse.urlencode(params)
    return successful(request_json(url, headers={"Access-Token": access_token}), "profile insights")


def count(value, field, day):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RuntimeError("Invalid TikTok {} for {}".format(field, day))
    return value


def parse_rows(data, start, end):
    raw = data.get("metrics")
    if not isinstance(raw, list):
        raise RuntimeError("TikTok profile insights returned no dated metrics list")
    rows, seen = [], set()
    for item in raw:
        if not isinstance(item, dict):
            raise RuntimeError("Malformed TikTok daily insight")
        try:
            day = date.fromisoformat(item["date"])
        except (KeyError, TypeError, ValueError):
            raise RuntimeError("Invalid TikTok daily insight date") from None
        if day < start or day > end or day in seen:
            raise RuntimeError("Unexpected or duplicate TikTok daily insight date")
        seen.add(day)
        stamp = day.isoformat()
        if item.get("video_views") is not None:
            rows.append([stamp, ACCOUNT, PLATFORM, "views_daily",
                         str(count(item["video_views"], "video_views", stamp))])
        if all(item.get(field) is not None for field in ("likes", "comments", "shares")):
            total = sum(count(item[field], field, stamp) for field in ("likes", "comments", "shares"))
            rows.append([stamp, ACCOUNT, PLATFORM, "engagements_daily", str(total)])
    return rows


def existing_rows():
    if not OUT.exists():
        return []
    with OUT.open(newline="", encoding="utf-8-sig") as source:
        return [row for row in csv.reader(source) if row and row != HEADER]


def save(new_rows, prior):
    keys = {tuple(row[:4]) for row in new_rows}
    merged = [row for row in prior if tuple(row[:4]) not in keys] + new_rows
    merged.sort(key=lambda row: tuple(row[:4]))
    temp = OUT.with_name(OUT.name + ".tiktok.tmp")
    with temp.open("w", newline="", encoding="utf-8") as target:
        writer = csv.writer(target)
        writer.writerow(HEADER)
        writer.writerows(merged)
    os.replace(temp, OUT)


def collection_window(prior, today, override=None):
    end = today - timedelta(days=2)  # TikTok's UTC daily data may take 24-48 hours.
    earliest = today - timedelta(days=59)
    if override:
        start = max(earliest, override)
    else:
        recorded = [date.fromisoformat(row[0]) for row in prior if len(row) >= 5 and
                    row[1:4] == [ACCOUNT, PLATFORM, "views_daily"]]
        start = max(earliest, max(recorded) - timedelta(days=14)) if recorded else earliest
    if start > end:
        raise RuntimeError("No completed TikTok reporting dates in requested window")
    return start, end


def main():
    names = ("TIKTOK_ACCOUNTS_CLIENT_ID", "TIKTOK_ACCOUNTS_CLIENT_SECRET",
             "TIKTOK_ACCOUNTS_REFRESH_TOKEN", "TIKTOK_ACCOUNTS_BUSINESS_ID",
             "TIKTOK_ACCOUNTS_SECRET_ROTATION_TOKEN", "GITHUB_REPOSITORY")
    values = [os.environ.get(name, "").strip() for name in names]
    if not all(values):
        raise RuntimeError("TikTok Accounts API credentials or secret rotation are not configured")
    client_id, client_secret, refresh_token, business_id, rotation_token, repository = values
    prior = existing_rows()
    override = os.environ.get("TIKTOK_ACCOUNTS_START_DATE")
    start, end = collection_window(prior, datetime.now(timezone.utc).date(),
                                   date.fromisoformat(override) if override else None)
    access_token, new_refresh_token = renew(client_id, client_secret, refresh_token, business_id)
    if new_refresh_token != refresh_token:
        persist_rotated_token(new_refresh_token, repository, rotation_token)
    data = fetch_insights(access_token, business_id, start, end)
    rows = parse_rows(data, start, end)
    if not rows:
        raise RuntimeError("TikTok returned no completed daily insight values")
    save(rows, prior)
    print("Saved {} TikTok daily metrics for {} through {} UTC".format(len(rows), start, end))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError) as exc:
        sys.exit(str(exc))
