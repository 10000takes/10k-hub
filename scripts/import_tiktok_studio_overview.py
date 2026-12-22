#!/usr/bin/env python3
"""Import dated 10K Takes TikTok Studio Overview counts into metrics.csv.

The export omits its year and reporting timezone. Supply the year explicitly;
dates are preserved as labeled by TikTok Studio. Run without --apply to preview.
"""
import argparse
import csv
import os
from datetime import datetime
from pathlib import Path

HEADER = ["date", "account", "platform", "metric", "value"]
SOURCE_HEADER = ["Date", "Video Views", "Profile Views", "Likes", "Comments", "Shares"]


def parse_count(value, field, label):
    try:
        number = int(value.replace(",", ""))
    except (AttributeError, ValueError):
        raise ValueError("Invalid {} on {}".format(field, label)) from None
    if number < 0:
        raise ValueError("Negative {} on {}".format(field, label))
    return number


def read_export(path, year):
    rows, seen = [], set()
    with Path(path).open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != SOURCE_HEADER:
            raise ValueError("Unexpected TikTok Studio Overview columns: {}".format(reader.fieldnames))
        for item in reader:
            label = item["Date"]
            try:
                day = datetime.strptime(label + " " + str(year), "%B %d %Y").date().isoformat()
            except (TypeError, ValueError):
                raise ValueError("Invalid TikTok Studio date: {}".format(label)) from None
            if day in seen:
                raise ValueError("Duplicate TikTok Studio date: {}".format(label))
            seen.add(day)
            views = parse_count(item["Video Views"], "Video Views", label)
            engagement = sum(parse_count(item[field], field, label)
                             for field in ("Likes", "Comments", "Shares"))
            rows.extend([[day, "10K Takes", "TikTok", "views_daily", str(views)],
                         [day, "10K Takes", "TikTok", "engagements_daily", str(engagement)]])
    if not rows:
        raise ValueError("TikTok Studio Overview export has no dated rows")
    return rows


def merge(existing, imported):
    by_key = {tuple(row[:4]): row for row in existing}
    additions = 0
    for row in imported:
        key = tuple(row[:4])
        if key in by_key and by_key[key] != row:
            raise ValueError("Stored TikTok value differs for {} {}. Review before importing.".format(
                row[0], row[3]))
        if key not in by_key:
            additions += 1
        by_key[key] = row
    return [by_key[key] for key in sorted(by_key)], additions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="TikTok Studio Overview CSV")
    parser.add_argument("--year", type=int, required=True, help="Year omitted by the TikTok export")
    parser.add_argument("--metrics", type=Path, default=Path("metrics.csv"))
    parser.add_argument("--apply", action="store_true", help="Write the validated rows")
    args = parser.parse_args()
    imported = read_export(args.source, args.year)
    with args.metrics.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.reader(source)
        header = next(reader)
        if header != HEADER:
            raise ValueError("Unexpected metrics.csv header")
        merged, additions = merge([row for row in reader if row], imported)
    days = sorted({row[0] for row in imported})
    print("{} TikTok dates ({} through {}); {} new metric rows".format(
        len(days), days[0], days[-1], additions))
    if args.apply and additions:
        temp = args.metrics.with_name(args.metrics.name + ".tiktok-studio.tmp")
        with temp.open("w", newline="", encoding="utf-8") as target:
            writer = csv.writer(target)
            writer.writerow(HEADER)
            writer.writerows(merged)
        os.replace(temp, args.metrics)
        print("Saved dated TikTok Studio counts")
    elif not args.apply:
        print("Preview only; pass --apply to save")


if __name__ == "__main__":
    main()
