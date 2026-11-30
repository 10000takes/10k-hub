#!/usr/bin/env python3
"""
Collects the main account's recent posts (last 30 days) on every platform except TikTok
and saves them to top_posts.csv with per-post numbers. The dashboard ranks last week's posts
from this file and compares each one with that platform's recent posts.
(TikTok is collected inside collect_tiktok.py because it shares that script's token refresh.)

Columns: snapshot,platform,url,posted,type,caption,views,likes,comments,shares,saves
Each run replaces a platform's rows, so the file always holds the latest numbers.
Set TOP_POSTS_X=0 to skip X, which charges a small fee per post read.
Standard library only.
"""
import os
import re
import sys
import time
import urllib.parse
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from campaign_common import save_top_posts, tp_row
from collect_posts import fetch, graph_get

DAYS = 30
CUTOFF = datetime.now(timezone.utc) - timedelta(days=DAYS)
CT = ZoneInfo("America/Chicago")
COLLECTION_DETAILS = {}
INITIAL_PAGE_POST_IDS = {}


def reporting_day_start():
    """Start of the requested Chicago reporting day (defaults to yesterday)."""
    value = os.environ.get("CONTENT_REPORT_PERFORMANCE_DATE", "").strip()
    day = date.fromisoformat(value) if value else datetime.now(CT).date() - timedelta(days=1)
    return datetime.combine(day, datetime.min.time(), CT).astimezone(timezone.utc)


def crossed_reporting_boundary(rows):
    timestamps = []
    for row in rows:
        try:
            value = row.get("timestamp") or row.get("created_time") if isinstance(row, dict) else row[3]
            timestamps.append(parse_time(value))
        except (IndexError, TypeError, ValueError):
            pass
    return bool(timestamps) and min(timestamps) < reporting_day_start()


def in_requested_reporting_day(timestamp):
    try:
        value = parse_time(timestamp)
        start = reporting_day_start()
        return start <= value < start + timedelta(days=1)
    except (TypeError, ValueError):
        return False


def graph_pages(first, platform, secrets=()):
    """Follow Graph API cursors through the 30-day window or yesterday's boundary."""
    rows = list(first.get("data", []))
    INITIAL_PAGE_POST_IDS[platform] = {item.get("id") for item in rows}
    page = first
    pages = 1
    boundary = crossed_reporting_boundary(rows)
    pagination_error = None
    while page.get("paging", {}).get("next") and pages < 25:
        if boundary:
            break
        try:
            page = fetch(page["paging"]["next"], secrets=secrets)
        except RuntimeError as error:
            pagination_error = "API error while fetching a later page"
            print("::warning::{} pagination stopped: {}".format(platform, pagination_error))
            break
        rows.extend(page.get("data", []))
        pages += 1
        boundary = crossed_reporting_boundary(rows)
    COLLECTION_DETAILS[platform] = {"total_api_rows_retrieved": len(rows), "page_count": pages,
        "unique_posts_retrieved": len({item.get("id") for item in rows if item.get("id")} ),
        "earliest_retrieved_publication_timestamp": min((item.get("timestamp") or item.get("created_time") for item in rows if item.get("timestamp") or item.get("created_time")), default=None),
        "latest_retrieved_publication_timestamp": max((item.get("timestamp") or item.get("created_time") for item in rows if item.get("timestamp") or item.get("created_time")), default=None),
        "requested_date_boundary_reached": boundary,
        "api_exhausted": not bool(page.get("paging", {}).get("next")),
        "collector_cap_reached": pages >= 25 and bool(page.get("paging", {}).get("next")) and not boundary,
        "pagination_stopped_reason": pagination_error}
    return rows


def parse_time(s):
    s = (s or "").replace("Z", "+00:00")
    s = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s)
    return datetime.fromisoformat(s)


def recent(ts):
    try:
        return parse_time(ts) >= CUTOFF
    except ValueError:
        return False


def multi(data):
    """Turn an insights response into {metric: value}."""
    out = {}
    for item in data.get("data", []):
        if "total_value" in item:
            out[item["name"]] = int(item["total_value"].get("value", 0))
        elif item.get("values"):
            out[item["name"]] = int(item["values"][0].get("value", 0))
    return out


# ---------------- YouTube ----------------
def youtube():
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        raise RuntimeError("YOUTUBE_API_KEY is not set")
    h = {"X-Goog-Api-Key": key}
    base = "https://www.googleapis.com/youtube/v3/"
    ch = fetch(base + "channels?" + urllib.parse.urlencode({"part": "contentDetails", "forHandle": "@10K_Takes"}), h, [key])
    uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    items, token, boundary, pages, pagination_error = [], None, False, 0, None
    while pages < 25:
        params = {"part": "contentDetails", "playlistId": uploads, "maxResults": 50}
        if token:
            params["pageToken"] = token
        try:
            page = fetch(base + "playlistItems?" + urllib.parse.urlencode(params), h, [key])
        except RuntimeError as error:
            if not pages:
                raise
            pagination_error = "API error while fetching a later page"
            print("::warning::YouTube pagination stopped: {}".format(pagination_error))
            break
        page_items = page.get("items", [])
        items.extend(page_items)
        pages += 1
        if any(item.get("contentDetails", {}).get("videoPublishedAt") and parse_time(item["contentDetails"]["videoPublishedAt"]) < reporting_day_start() for item in page_items):
            boundary = True
            break
        token = page.get("nextPageToken")
        if not token:
            break
    COLLECTION_DETAILS["YouTube"] = {"total_api_rows_retrieved": len(items), "page_count": pages,
        "unique_posts_retrieved": len({item.get("contentDetails", {}).get("videoId") for item in items}),
        "earliest_retrieved_publication_timestamp": min((item.get("contentDetails", {}).get("videoPublishedAt") for item in items if item.get("contentDetails", {}).get("videoPublishedAt")), default=None),
        "latest_retrieved_publication_timestamp": max((item.get("contentDetails", {}).get("videoPublishedAt") for item in items if item.get("contentDetails", {}).get("videoPublishedAt")), default=None),
        "requested_date_boundary_reached": boundary, "api_exhausted": not bool(token),
        "collector_cap_reached": pages >= 25 and bool(token) and not boundary,
        "pagination_stopped_reason": pagination_error}
    ids = [i["contentDetails"]["videoId"] for i in items]
    rows = []
    if ids:
        vids = fetch(base + "videos?" + urllib.parse.urlencode(
            {"part": "snippet,statistics,contentDetails", "id": ",".join(ids)}), h, [key]).get("items", [])
        for v in vids:
            sn, st = v["snippet"], v.get("statistics", {})
            if not recent(sn["publishedAt"]):
                continue
            m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", v.get("contentDetails", {}).get("duration", ""))
            secs = (int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)) if m else 999
            rows.append(tp_row("YouTube", "https://youtube.com/watch?v=" + v["id"], sn["publishedAt"],
                               "Short" if secs <= 60 else "Video", sn.get("title"),
                               st.get("viewCount"), st.get("likeCount"), st.get("commentCount"), 0, 0,
                               secs if secs != 999 else None))
    return rows


# ---------------- X / Twitter ----------------
def x_posts():
    if os.environ.get("TOP_POSTS_X", "1") == "0":
        print("X skipped (TOP_POSTS_X=0)")
        return None
    token = os.environ.get("X_BEARER_TOKEN", "").strip()
    if not token:
        raise RuntimeError("X_BEARER_TOKEN is not set")
    h = {"Authorization": "Bearer " + token}
    uid = fetch("https://api.x.com/2/users/by/username/10K_Takes", h, [token])["data"]["id"]
    q = urllib.parse.urlencode({"max_results": 30, "exclude": "retweets,replies", "tweet.fields": "created_at,public_metrics,text,referenced_tweets",
                                "start_time": CUTOFF.strftime("%Y-%m-%dT%H:%M:%SZ")})
    rows = []
    data = fetch("https://api.x.com/2/users/{}/tweets?{}".format(uid, q), h, [token])
    tweets = data.get("data", [])
    boundary = crossed_reporting_boundary([dict(timestamp=t.get("created_at")) for t in tweets])
    COLLECTION_DETAILS["X/Twitter"] = {"total_api_rows_retrieved": len(tweets), "page_count": 1,
        "unique_posts_retrieved": len({t.get("id") for t in tweets}),
        "earliest_retrieved_publication_timestamp": min((t.get("created_at") for t in tweets if t.get("created_at")), default=None),
        "latest_retrieved_publication_timestamp": max((t.get("created_at") for t in tweets if t.get("created_at")), default=None),
        "requested_date_boundary_reached": boundary, "api_exhausted": not bool((data.get("meta") or {}).get("next_token")),
        "collector_cap_reached": len(tweets) >= 30 and not boundary,
        "pagination_limited_by_paid_api_budget": bool((data.get("meta") or {}).get("next_token") and not boundary)}
    for t in tweets:
        m = t.get("public_metrics", {})
        kind = "Quote" if any(r.get("type") == "quoted" for r in t.get("referenced_tweets", [])) else "Post"
        rows.append(tp_row("X/Twitter", "https://x.com/10K_Takes/status/" + t["id"], t["created_at"], kind, t.get("text"),
                           m.get("impression_count"), m.get("like_count"), m.get("reply_count"),
                           (m.get("retweet_count") or 0) + (m.get("quote_count") or 0), m.get("bookmark_count")))
    return rows


# ---------------- Instagram ----------------
def instagram():
    ig, tok = os.environ.get("INSTAGRAM_ACCOUNT_ID", "").strip(), os.environ.get("FACEBOOK_PAGE_TOKEN", "").strip()
    if not ig or not tok:
        raise RuntimeError("INSTAGRAM_ACCOUNT_ID / FACEBOOK_PAGE_TOKEN not set")
    media = graph_pages(graph_get(ig + "/media", {"fields": "id,permalink,timestamp,media_type,media_product_type,caption,like_count,comments_count",
                                      "limit": 25}, tok), "Instagram", [tok])
    rows = []
    for m in media:
        if not recent(m.get("timestamp")):
            continue
        ins = {}
        if m.get("id") in INITIAL_PAGE_POST_IDS.get("Instagram", set()) or in_requested_reporting_day(m.get("timestamp")):
            try:
                ins = multi(graph_get(m["id"] + "/insights", {"metric": "views,shares,saved"}, tok))
            except RuntimeError:
                for metric in ("views", "shares", "saved"):
                    try:
                        ins.update(multi(graph_get(m["id"] + "/insights", {"metric": metric}, tok)))
                    except RuntimeError:
                        pass
        kind = "Reel" if m.get("media_product_type") == "REELS" else {"CAROUSEL_ALBUM": "Carousel", "VIDEO": "Video"}.get(m.get("media_type"), "Image")
        rows.append(tp_row("Instagram", m["permalink"], m["timestamp"], kind, m.get("caption"), ins.get("views"),
                           m.get("like_count"), m.get("comments_count"), ins.get("shares"), ins.get("saved")))
    return rows


# ---------------- Facebook ----------------
def facebook():
    pid, tok = os.environ.get("FACEBOOK_PAGE_ID", "").strip(), os.environ.get("FACEBOOK_PAGE_TOKEN", "").strip()
    if not pid or not tok:
        raise RuntimeError("FACEBOOK_PAGE_ID / FACEBOOK_PAGE_TOKEN not set")
    posts = graph_pages(graph_get(pid + "/posts", {
        "fields": "id,created_time,permalink_url,message,status_type,shares,reactions.summary(true).limit(0),comments.summary(true).limit(0)",
        "limit": 25, "since": int(CUTOFF.timestamp())}, tok), "Facebook", [tok])
    rows = []
    for p in posts:
        views = None
        if p.get("id") in INITIAL_PAGE_POST_IDS.get("Facebook", set()) or in_requested_reporting_day(p.get("created_time")):
            try:
                views = multi(graph_get(p["id"] + "/insights", {"metric": "post_media_view"}, tok)).get("post_media_view")
            except RuntimeError as e:
                print("::notice::Facebook views unavailable for a post: {}".format(str(e)[:120]))
        kind = {"added_video": "Video", "added_photos": "Photo", "shared_story": "Link"}.get(p.get("status_type"), "Post")
        rows.append(tp_row("Facebook", p.get("permalink_url", ""), p["created_time"], kind, p.get("message"), views,
                           (p.get("reactions", {}).get("summary") or {}).get("total_count"),
                           (p.get("comments", {}).get("summary") or {}).get("total_count"),
                           (p.get("shares") or {}).get("count", 0), 0))
    return rows


# ---------------- Threads ----------------
def threads():
    tok = os.environ.get("THREADS_ACCESS_TOKEN_10K_TAKES", "").strip()
    if not tok:
        raise RuntimeError("THREADS_ACCESS_TOKEN_10K_TAKES is not set")
    base = "https://graph.threads.net/v1.0/"
    posts = graph_pages(fetch(base + "me/threads?" + urllib.parse.urlencode(
        {"fields": "id,permalink,timestamp,text,media_type", "limit": 25, "access_token": tok}), None, [tok]), "Threads", [tok])
    rows = []
    for p in posts:
        if not recent(p.get("timestamp")):
            continue
        ins = {}
        if p.get("id") in INITIAL_PAGE_POST_IDS.get("Threads", set()) or in_requested_reporting_day(p.get("timestamp")):
            try:
                ins = multi(fetch(base + p["id"] + "/insights?" + urllib.parse.urlencode(
                    {"metric": "views,likes,replies,reposts,quotes", "access_token": tok}), None, [tok]))
            except RuntimeError as e:
                print("::notice::Threads insights unavailable for a post: {}".format(str(e)[:120]))
        kind = {"IMAGE": "Image", "VIDEO": "Video", "CAROUSEL_ALBUM": "Carousel"}.get(p.get("media_type"), "Text")
        rows.append(tp_row("Threads", p["permalink"], p["timestamp"], kind, p.get("text"), ins.get("views"), ins.get("likes"),
                           ins.get("replies"), (ins.get("reposts") or 0) + (ins.get("quotes") or 0), 0))
    return rows


JOBS = [("YouTube", youtube), ("X/Twitter", x_posts), ("Instagram", instagram), ("Facebook", facebook), ("Threads", threads)]


def record_collection(platform, started_at, status, rows=None, error=None):
    """Write optional sanitized validation telemetry; normal scheduled runs are unchanged."""
    path = os.environ.get("CONTENT_COLLECTION_STATUS_FILE", "").strip()
    if not path:
        return
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {"platforms": {}}
    rows = rows or []
    details = COLLECTION_DETAILS.get(platform, {})
    timestamps = []
    for row in rows:
        try:
            timestamps.append(parse_time(row[3]).astimezone(timezone.utc).isoformat())
        except (IndexError, TypeError, ValueError):
            pass
    boundary = details.get("requested_date_boundary_reached", crossed_reporting_boundary(rows))
    api_exhausted = details.get("api_exhausted", False)
    cap_reached = details.get("collector_cap_reached", False)
    pagination_error = details.get("pagination_stopped_reason")
    coverage = "Failed" if status == "failed" else "Complete" if boundary or api_exhausted else "Partial" if cap_reached or pagination_error else "Unknown"
    item = {"status": status, "started_at": started_at, "completed_at": datetime.now(timezone.utc).isoformat(),
            "total_api_rows_retrieved": details.get("total_api_rows_retrieved", len(rows)),
            "unique_posts_retrieved": details.get("unique_posts_retrieved", len({(str(row[1]).casefold(), str(row[2])) for row in rows if len(row) > 2})),
            "posts_returned": len(rows), "earliest_retrieved_publication_timestamp": details.get("earliest_retrieved_publication_timestamp", min(timestamps) if timestamps else None),
            "latest_retrieved_publication_timestamp": details.get("latest_retrieved_publication_timestamp", max(timestamps) if timestamps else None),
            "page_count": details.get("page_count", 1), "collector_cap_reached": cap_reached,
            "requested_date_boundary_reached": boundary, "api_exhausted": api_exhausted,
            "coverage_status": coverage,
            "coverage_reason": ("Requested date boundary reached" if boundary else "API returned no further pages" if api_exhausted else "Paid API pagination was held at the approved collection cap" if details.get("pagination_limited_by_paid_api_budget") else "Pagination stopped after a sanitized API error: " + pagination_error if pagination_error else "Collector/API cap reached before requested date boundary" if cap_reached else "Collector coverage could not be established")}
    latest_row_timestamp = None
    if timestamps:
        latest_instant = max(parse_time(row[3]).astimezone(timezone.utc) for row in rows if len(row) > 3)
        latest_row_timestamp = next((row[3] for row in rows if len(row) > 3 and
                                     parse_time(row[3]).astimezone(timezone.utc) == latest_instant), None)
    item["newest_post_timestamp"] = latest_row_timestamp or item["latest_retrieved_publication_timestamp"]
    if error:
        secrets = [value for key, value in os.environ.items() if "TOKEN" in key or "SECRET" in key or "KEY" in key if value]
        detail = str(error)
        for secret in secrets:
            detail = detail.replace(secret, "[redacted]")
        item["error"] = detail[:240]
    data.setdefault("platforms", {})[platform] = item
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(temporary, path)


def main():
    failed = []
    for platform, fn in JOBS:
        started_at = datetime.now(timezone.utc).isoformat()
        try:
            rows = fn()
        except (RuntimeError, KeyError, IndexError) as e:
            failed.append(platform)
            record_collection(platform, started_at, "failed", error=e)
            print("::error::{}: {}".format(platform, e))
            continue
        if rows is None:
            record_collection(platform, started_at, "skipped")
            continue
        save_top_posts(platform, rows)
        record_collection(platform, started_at, "success", rows=rows)
        print("{}: {} post(s) from the last {} days saved".format(platform, len(rows), DAYS))
    if failed:
        sys.exit("Failed: " + ", ".join(failed))


if __name__ == "__main__":
    main()
