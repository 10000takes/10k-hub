#!/usr/bin/env python3
"""Import completed days from an owned X Analytics account Overview CSV.

X calls its account-wide post views "Impressions". The Hub records that count
as views_daily and impressions_daily. Video/Media views are different measures.
The export has no account identifier or capture time, so both the account and
last fully completed date must be supplied explicitly. Preview is the default.
"""
import argparse
import csv
import os
from datetime import date, datetime
from pathlib import Path

HEADER = ["date", "account", "platform", "metric", "value"]
SOURCE_HEADER = ["Date", "Impressions", "Likes", "Engagements", "Bookmarks",
                 "Shares", "New follows", "Unfollows", "Replies", "Reposts",
                 "Profile visits", "Create Post", "Video views", "Media views"]
ACCOUNT = "10K Takes"


def count(value, field, label):
    try:
        number = int(value.replace(",", ""))
    except (AttributeError, ValueError):
        raise ValueError(f"Invalid {field} on {label}") from None
    if number < 0:
        raise ValueError(f"Negative {field} on {label}")
    return number


def read_export(path, through):
    rows, seen, excluded = [], set(), []
    with Path(path).open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != SOURCE_HEADER:
            raise ValueError(f"Unexpected X account Overview columns: {reader.fieldnames}")
        for item in reader:
            label = item["Date"]
            try:
                day = datetime.strptime(label, "%a, %b %d, %Y").date()
                if day.strftime("%a, %b %-d, %Y") != label:
                    raise ValueError
            except (TypeError, ValueError):
                raise ValueError(f"Invalid X Overview date: {label}") from None
            if day in seen:
                raise ValueError(f"Duplicate X Overview date: {label}")
            seen.add(day)
            impressions = count(item["Impressions"], "Impressions", label)
            engagements = count(item["Engagements"], "Engagements", label)
            if day > through:
                excluded.append(day.isoformat())
                continue
            rows.extend([[day.isoformat(), ACCOUNT, "X/Twitter", metric, str(value)]
                         for metric, value in (("impressions_daily", impressions),
                                               ("views_daily", impressions),
                                               ("engagements_daily", engagements))])
    if not seen:
        raise ValueError("X account Overview export has no dated rows")
    if not rows:
        raise ValueError("No completed X Overview days on or before --through")
    return rows, excluded


def merge(existing, imported):
    by_key = {tuple(row[:4]): row for row in existing}
    additions = 0
    for row in imported:
        key = tuple(row[:4])
        if key in by_key and by_key[key] != row:
            raise ValueError(f"Stored X Overview value differs for {row[0]} {row[3]}; review before importing")
        if key not in by_key:
            additions += 1
        by_key[key] = row
    return [by_key[key] for key in sorted(by_key)], additions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Owned X Analytics account Overview CSV")
    parser.add_argument("--account", choices=[ACCOUNT], required=True,
                        help="Confirm the export belongs to this signed-in X account")
    parser.add_argument("--through", type=date.fromisoformat, required=True,
                        help="Last day known complete when the export was captured (YYYY-MM-DD)")
    parser.add_argument("--metrics", type=Path, default=Path("metrics.csv"))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    imported, excluded = read_export(args.source, args.through)
    with args.metrics.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.reader(source)
        if next(reader) != HEADER:
            raise ValueError("Unexpected metrics.csv header")
        merged, additions = merge([row for row in reader if row], imported)
    days = sorted({row[0] for row in imported})
    print(f"{len(days)} completed X days ({days[0]} through {days[-1]}); "
          f"{additions} new metric rows; excluded later dates: {', '.join(sorted(excluded)) or 'none'}")
    if args.apply and additions:
        temp = args.metrics.with_name(args.metrics.name + ".x-overview.tmp")
        with temp.open("w", newline="", encoding="utf-8") as target:
            writer = csv.writer(target)
            writer.writerow(HEADER)
            writer.writerows(merged)
        os.replace(temp, args.metrics)
        print("Saved X account Overview counts")
    elif not args.apply:
        print("Preview only; pass --apply to save")


if __name__ == "__main__":
    main()
