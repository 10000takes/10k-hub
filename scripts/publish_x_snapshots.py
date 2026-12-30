"""Publish X's daily CSV rows without overwriting other collectors' updates.

Run only from the clean GitHub Actions checkout after the X collectors. The
collector files are read before each attempt resets to the latest main branch.
"""

import argparse
import csv
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


FILES = {
    "followers.csv": ("date", "account", "platform"),
    "x_post_snapshots.csv": ("date", "post_id"),
    "x_daily_estimates.csv": ("date",),
}


def read_csv(path):
    if not path.exists():
        return None, []
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames:
            raise ValueError(f"Missing CSV header: {path}")
        return reader.fieldnames, list(reader)


def merge_rows(existing, incoming, key_fields):
    """Keep remote records and replace matching rows from this collection."""
    by_key = {tuple(row[field] for field in key_fields): row for row in existing}
    for row in incoming:
        by_key[tuple(row[field] for field in key_fields)] = row
    return [by_key[key] for key in sorted(by_key)]


def merge_file_rows(name, existing, incoming, key_fields):
    if name == "followers.csv":
        return merge_rows(existing, incoming, key_fields)
    # Post counters and their interval estimate form one daily capture. Never
    # mix two different captures of the same day or double count estimates.
    existing_dates = {row["date"] for row in existing}
    novel = [row for row in incoming if row["date"] not in existing_dates]
    return merge_rows(existing, novel, key_fields)


def write_csv(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)


def git(*args, check=True):
    result = subprocess.run(["git", *args], text=True, capture_output=True)
    if check and result.returncode:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=datetime.now(ZoneInfo("America/Chicago")).date().isoformat())
    args = parser.parse_args()
    if os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("This publisher runs only in GitHub Actions")
    if git("branch", "--show-current").stdout.strip() != "main":
        sys.exit("This publisher requires the main branch checkout")

    collected = {}
    for name, key_fields in FILES.items():
        path = Path(name)
        header, rows = read_csv(path)
        if header is None:
            continue
        new_rows = [row for row in rows if row["date"] == args.date]
        if name == "followers.csv":
            new_rows = [row for row in new_rows if row["platform"] == "X/Twitter"]
        if new_rows:
            collected[name] = (header, new_rows, key_fields)
    if not collected:
        print(f"No X snapshots collected for {args.date}.")
        return

    git("config", "user.name", "github-actions[bot]")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    for attempt in range(1, 5):
        git("fetch", "origin", "main")
        git("reset", "--hard", "origin/main")
        for name, (header, new_rows, key_fields) in collected.items():
            path = Path(name)
            remote_header, existing = read_csv(path)
            if remote_header is not None and remote_header != header:
                raise ValueError(f"CSV header changed on main: {name}")
            merged = merge_file_rows(name, existing, new_rows, key_fields)
            if merged != existing:
                write_csv(path, header, merged)
                git("add", name)
        if git("diff", "--cached", "--quiet", check=False).returncode != 0:
            git("commit", "-m", f"Save daily X follower snapshots {args.date}")
            push = git("push", "origin", "HEAD:main", check=False)
            if push.returncode == 0:
                print(f"Published X snapshots for {args.date}.")
                return
            if "non-fast-forward" not in push.stderr and "fetch first" not in push.stderr:
                raise RuntimeError(f"git push failed: {push.stderr.strip()}")
            print(f"main changed during publish; retrying ({attempt}/4).")
            time.sleep(attempt)
        else:
            print(f"X snapshots for {args.date} are already on main.")
            return
    raise RuntimeError("Could not publish X snapshots after four attempts")


if __name__ == "__main__":
    main()
