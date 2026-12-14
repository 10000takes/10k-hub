#!/usr/bin/env python3
"""Save capped public X post snapshots and partial interval estimates.

The first run establishes a baseline. Subsequent runs compare public counters
for up to 100 recent original posts. These are collection-interval estimates,
not complete calendar-day or account-wide analytics.
"""
import csv
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HANDLE = "10K_Takes"
MAX_POSTS = 100  # One capped post read request per run.
SNAPSHOTS = Path("x_post_snapshots.csv")
ESTIMATES = Path("x_daily_estimates.csv")
SNAPSHOT_HEADER = ["date", "captured_at_utc", "post_id", "created_at_utc", "impressions", "engagements"]
ESTIMATE_HEADER = ["date", "period_start_utc", "period_end_utc", "impressions_estimate", "engagements_estimate", "posts_covered", "new_posts", "posts_missing", "posts_without_impressions", "counter_resets"]


def read_csv(path, header):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != header:
            raise ValueError(f"Unexpected header in {path}")
        return list(reader)


def write_csv(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)


def api(path, params, token):
    url = "https://api.x.com/2/" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"X API returned HTTP {error.code}; check app enrollment and credits") from error


def parse_count(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def snapshot_posts(posts, today, captured_at):
    rows = []
    for post in posts:
        metrics = post.get("public_metrics") or {}
        counts = [parse_count(metrics.get(k)) for k in ("like_count", "reply_count", "retweet_count", "quote_count")]
        impressions = parse_count(metrics.get("impression_count"))
        rows.append({"date": today, "captured_at_utc": captured_at, "post_id": str(post["id"]),
                     "created_at_utc": post.get("created_at", ""),
                     "impressions": "" if impressions is None else impressions,
                     "engagements": "" if any(v is None for v in counts) else sum(counts)})
    return rows


def estimate(previous, current):
    """Count changes on overlapping posts and first-seen posts created in interval."""
    old = {row["post_id"]: row for row in previous}
    start = previous[0]["captured_at_utc"]
    result = {"date": current[0]["date"], "period_start_utc": start,
              "period_end_utc": current[0]["captured_at_utc"], "impressions_estimate": 0,
              "engagements_estimate": 0, "posts_covered": 0, "new_posts": 0,
              "posts_missing": len(old) - len({r["post_id"] for r in current} & old.keys()),
              "posts_without_impressions": 0, "counter_resets": 0}
    for row in current:
        prior = old.get(row["post_id"])
        if prior is None:
            # A post first seen today may have accumulated all of its counts
            # since the previous capture, but older first-seen posts cannot.
            if not row["created_at_utc"] or row["created_at_utc"] <= start:
                continue
            result["new_posts"] += 1
        result["posts_covered"] += 1
        for source, target in (("impressions", "impressions_estimate"),
                               ("engagements", "engagements_estimate")):
            if row[source] == "" or (prior is not None and prior[source] == ""):
                if source == "impressions":
                    result["posts_without_impressions"] += 1
                continue
            delta = int(row[source]) - (int(prior[source]) if prior else 0)
            if delta < 0:
                result["counter_resets"] += 1
            else:
                result[target] += delta
    return result


def main():
    token = os.environ.get("X_BEARER_TOKEN", "").strip()
    if not token:
        raise RuntimeError("X_BEARER_TOKEN is required")
    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo("America/Chicago")).date().isoformat()
    captured_at = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    history = read_csv(SNAPSHOTS, SNAPSHOT_HEADER)
    if any(row["date"] == today for row in history):
        print(f"X snapshot already saved for {today}; skipping API reads")
        return
    previous_date = max((row["date"] for row in history), default=None)
    previous = [row for row in history if row["date"] == previous_date]
    user = api("users/by/username/" + HANDLE, {}, token)
    uid = (user.get("data") or {}).get("id")
    if not uid:
        raise RuntimeError("X account lookup did not return a user ID")
    page = api(f"users/{uid}/tweets", {"max_results": MAX_POSTS, "exclude": "retweets",
                                          "tweet.fields": "created_at,public_metrics"}, token)
    posts = page.get("data", [])
    if not posts:
        raise RuntimeError("X returned no posts; baseline was not changed")
    current = snapshot_posts(posts[:MAX_POSTS], today, captured_at)
    if previous:
        estimates = [row for row in read_csv(ESTIMATES, ESTIMATE_HEADER) if row["date"] != today]
        interval = estimate(previous, current)
        if interval["posts_covered"]:
            estimates.append(interval)
            write_csv(ESTIMATES, ESTIMATE_HEADER, estimates)
        else:
            print("No comparable X posts; no interval estimate saved")
    write_csv(SNAPSHOTS, SNAPSHOT_HEADER, history + current)
    print(f"Saved {len(current)} X post counters for {today}; " +
          ("partial interval estimate saved" if previous else "baseline only"))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, urllib.error.URLError) as error:
        sys.exit(str(error))
