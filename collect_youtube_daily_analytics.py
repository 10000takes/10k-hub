#!/usr/bin/env python3
"""Collect actual daily 10K Takes YouTube Analytics (Pacific reporting days).

The public Data API key identifies the intended channel. A separate OAuth grant
with yt-analytics.readonly authorizes Analytics reports for that channel. This
never derives daily activity from lifetime video counters.
"""
import argparse
import csv
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HANDLE = "@10K_Takes"
ACCOUNT = "10K Takes"
PLATFORM = "YouTube"
OUT = Path("metrics.csv")
HEADER = ["date", "account", "platform", "metric", "value"]
TOKEN_URL = "https://oauth2.googleapis.com/token"
REPORT_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
CHANNEL_URL = "https://www.googleapis.com/youtube/v3/channels"
METRICS = ("views", "likes", "comments", "subscribersGained", "subscribersLost")
PAGE_SIZE = 500


def request_json(url, *, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        # Never print request URLs, tokens or response bodies in CI logs.
        raise RuntimeError("{} returned HTTP {}".format(url.split("?")[0], exc.code)) from None
    except urllib.error.URLError as exc:
        raise RuntimeError("{} could not be reached: {}".format(url.split("?")[0], exc.reason)) from None


def access_token(client_id, client_secret, refresh_token):
    body = urllib.parse.urlencode({"client_id": client_id, "client_secret": client_secret,
                                   "refresh_token": refresh_token,
                                   "grant_type": "refresh_token"}).encode("utf-8")
    data = request_json(TOKEN_URL, data=body,
                        headers={"Content-Type": "application/x-www-form-urlencoded"})
    token = data.get("access_token")
    if not token:
        raise RuntimeError("Google did not return an access token")
    return token


def channel_id(api_key):
    url = CHANNEL_URL + "?" + urllib.parse.urlencode({"part": "id", "forHandle": HANDLE})
    data = request_json(url, headers={"X-Goog-Api-Key": api_key})
    items = data.get("items") or []
    if len(items) != 1 or not items[0].get("id"):
        raise RuntimeError("Could not uniquely identify YouTube channel " + HANDLE)
    return items[0]["id"]


def fetch_report(token, channel, start, end):
    rows = []
    index = 1
    while True:
        params = {"ids": "channel==" + channel, "startDate": start.isoformat(),
                  "endDate": end.isoformat(), "metrics": ",".join(METRICS),
                  "dimensions": "day", "sort": "day", "maxResults": PAGE_SIZE,
                  "startIndex": index}
        data = request_json(REPORT_URL + "?" + urllib.parse.urlencode(params),
                            headers={"Authorization": "Bearer " + token})
        headers = [item.get("name") for item in data.get("columnHeaders", [])]
        if headers != ["day", *METRICS]:
            raise RuntimeError("Unexpected YouTube Analytics report columns: {}".format(headers))
        page = data.get("rows") or []
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        index += PAGE_SIZE


def parse_rows(raw, start, end):
    out = []
    seen = set()
    for item in raw:
        if not isinstance(item, list) or len(item) != 6:
            raise RuntimeError("Malformed YouTube Analytics daily row")
        try:
            day = date.fromisoformat(item[0])
        except (TypeError, ValueError):
            raise RuntimeError("Invalid YouTube Analytics daily date") from None
        if not start <= day <= end or day in seen:
            raise RuntimeError("Unexpected or duplicate YouTube Analytics date: {}".format(day))
        seen.add(day)
        numbers = []
        for metric, value in zip(METRICS, item[1:]):
            # Preserve signed daily corrections from Analytics instead of
            # dropping the entire report. Net subscriber growth is signed too.
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or int(value) != value):
                raise RuntimeError("Invalid YouTube Analytics {} count on {}: {!r}".format(
                    metric, day, value))
            numbers.append(int(value))
        views, likes, comments, gained, lost = numbers
        out.extend([[day.isoformat(), ACCOUNT, PLATFORM, "views_daily", str(views)],
                    [day.isoformat(), ACCOUNT, PLATFORM, "engagements_daily", str(likes + comments)],
                    [day.isoformat(), ACCOUNT, PLATFORM, "followers_gained_daily", str(gained - lost)]])
    return out


def existing_rows():
    if not OUT.exists():
        return []
    with OUT.open(newline="", encoding="utf-8-sig") as source:
        return [row for row in csv.reader(source) if row and row != HEADER]


def start_date(rows, end, override=None):
    if override:
        return override
    days = [date.fromisoformat(row[0]) for row in rows if len(row) >= 5 and
            row[1:4] == [ACCOUNT, PLATFORM, "views_daily"]]
    # Revisit recent data because YouTube Analytics can finalize late.
    return max(date(2026, 1, 1), max(days) - timedelta(days=14)) if days else max(
        date(2026, 1, 1), end - timedelta(days=365))


def save(new_rows, rows):
    keys = {tuple(row[:4]) for row in new_rows}
    merged = [row for row in rows if tuple(row[:4]) not in keys] + new_rows
    merged.sort(key=lambda row: tuple(row[:4]))
    temporary = OUT.with_name(OUT.name + ".youtube.tmp")
    with temporary.open("w", newline="", encoding="utf-8") as target:
        writer = csv.writer(target)
        writer.writerow(HEADER)
        writer.writerows(merged)
    os.replace(temporary, OUT)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", type=date.fromisoformat,
                        help="First Pacific reporting date to retrieve (YYYY-MM-DD)")
    args = parser.parse_args(argv)
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    client_id = os.environ.get("YT_ANALYTICS_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YT_ANALYTICS_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YT_ANALYTICS_REFRESH_TOKEN", "").strip()
    if not all((key, client_id, client_secret, refresh_token)):
        raise RuntimeError("YouTube Analytics OAuth is not configured; see docs/youtube-daily-analytics.md")
    # Analytics reports use Pacific dates, independent of the Hub's Chicago day.
    end = datetime.now(ZoneInfo("America/Los_Angeles")).date() - timedelta(days=1)
    prior = existing_rows()
    start = start_date(prior, end, args.start_date)
    if start > end:
        raise RuntimeError("Start date is after the latest completed Pacific day")
    token = access_token(client_id, client_secret, refresh_token)
    channel = channel_id(key)
    raw = fetch_report(token, channel, start, end)
    new = parse_rows(raw, start, end)
    if not new:
        print("YouTube Analytics returned no finalized daily rows through {}.".format(end))
        return
    save(new, prior)
    dates = len(new) // 3
    print("Saved {} YouTube Analytics reporting days ({} through {}, Pacific Time).".format(
        dates, new[0][0], new[-1][0]))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        sys.exit("YouTube daily analytics: " + str(error))
