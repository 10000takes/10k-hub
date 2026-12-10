#!/usr/bin/env python3
"""
10K Takes: Facebook Page views and engagement collector (main Page).

Saves rolling summary and dated daily rows to metrics.csv:
  views_7d         Page media views over the last 7 completed days;
                   distinct from Page impressions
  engagements_7d   post engagements over the last 7 days
  views_daily / engagements_daily  provider-reported completed days
  impressions_daily  Page impressions if this account/API version exposes them

Needs FACEBOOK_PAGE_ID and FACEBOOK_PAGE_TOKEN (same secrets as the follower
script). The token must carry the read_insights permission.
Standard library only.
"""
import csv
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

GRAPH_VERSION = "v26.0"
ACCOUNT = "10K Takes"
PLATFORM = "Facebook"
OUT = "metrics.csv"
HEADER = ["date", "account", "platform", "metric", "value"]
METRICS = {"views_7d": "page_media_view", "engagements_7d": "page_post_engagements",
           "impressions_7d": "page_impressions"}


def week_series(page_id, token, metric, today=None):
    today = today or datetime.now(ZoneInfo("America/Chicago")).date()
    until = today.isoformat()
    since = (today - timedelta(days=7)).isoformat()
    url = "https://graph.facebook.com/{}/{}/insights?".format(GRAPH_VERSION, page_id) + \
        urllib.parse.urlencode({"metric": metric, "period": "day", "since": since, "until": until})
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError("{} error {}: {}".format(metric, e.code, e.read().decode("utf-8", "replace")[:300]))
    except urllib.error.URLError as e:
        raise RuntimeError("{} unreachable: {}".format(metric, e.reason))
    for item in data.get("data", []):
        if item.get("name") == metric:
            daily = []
            for point in item.get("values", []):
                value, end_time = point.get("value"), point.get("end_time")
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not end_time:
                    continue
                # A daily insight's end_time is the exclusive end of its day.
                try:
                    end_day = date.fromisoformat(end_time[:10])
                except ValueError:
                    continue
                day = end_day - timedelta(days=1)
                if today - timedelta(days=7) <= day < today:
                    daily.append((day.isoformat(), int(value)))
            if not daily:
                raise RuntimeError("{} returned no dated completed-day values".format(metric))
            return daily
    raise RuntimeError("{} returned no data: {}".format(metric, json.dumps(data)[:200]))


def save(new_rows):
    rows = []
    if os.path.exists(OUT):
        with open(OUT, newline="", encoding="utf-8") as f:
            rows = [r for r in csv.reader(f) if r and r != HEADER]
    keys = {tuple(r[:4]) for r in new_rows}
    rows = [r for r in rows if tuple(r[:4]) not in keys] + new_rows
    rows.sort(key=lambda r: (r[0], r[1], r[2], r[3]))
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)


def main():
    page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
    token = os.environ.get("FACEBOOK_PAGE_TOKEN", "").strip()
    if not page_id or not token:
        sys.exit("Set FACEBOOK_PAGE_ID and FACEBOOK_PAGE_TOKEN first.")
    today, rows, failed = datetime.now(ZoneInfo("America/Chicago")).date(), [], []
    for name, metric in METRICS.items():
        try:
            daily = week_series(page_id, token, metric, today)
        except RuntimeError as e:
            if name != "impressions_7d":
                failed.append(name)
            print("::warning::{}".format(e))
            continue
        value = sum(v for _, v in daily)
        rows.append([today.isoformat(), ACCOUNT, PLATFORM, name, str(value)])
        rows.extend([[day, ACCOUNT, PLATFORM, name.replace("_7d", "_daily"), str(v)] for day, v in daily])
        print("{} | {} | {} | {}={:,}; {} completed days".format(today, ACCOUNT, PLATFORM, name, value, len(daily)))
    if rows:
        save(rows)
    if failed:
        sys.exit("Not saved: " + ", ".join(failed))


if __name__ == "__main__":
    main()
