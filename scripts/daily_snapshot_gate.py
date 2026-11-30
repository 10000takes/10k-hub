#!/usr/bin/env python3
"""Gate and persist daily content-snapshot attempts without duplicate API pulls."""
import argparse
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".github" / "content-report-data"
TZ = ZoneInfo("America/Chicago")
EXPECTED_PLATFORMS = ("YouTube", "X/Twitter", "Instagram", "Facebook", "Threads", "TikTok")


def decide(event, now, snapshot_exists, attempt_exists, force=False):
    if event == "workflow_dispatch":
        if snapshot_exists and not force:
            return False, "SKIPPED_SNAPSHOT_EXISTS", "Today's snapshot is already saved; use force only for an intentional recollection."
        if attempt_exists and not force:
            return False, "SKIPPED_PREVIOUS_ATTEMPT", "A collection attempt is already recorded without a completed snapshot; inspect it before an explicit retry."
        return True, "READY", "Manual collection requested."
    if snapshot_exists:
        return False, "SKIPPED_SNAPSHOT_EXISTS", "Today's snapshot is already saved; no API calls were made."
    if attempt_exists:
        return False, "SKIPPED_PREVIOUS_ATTEMPT", "A collection attempt is already recorded without a completed snapshot; no repeat API calls were made."
    if now.astimezone(TZ).hour > 6:
        return False, "SKIPPED_OUTSIDE_RECOVERY_WINDOW", "No snapshot exists and the 00:00–06:59 America/Chicago recovery window has passed."
    return True, "READY", "No snapshot or prior attempt exists; this run may collect once."


def attempt_path(day):
    return STATE / "attempts" / (day + ".json")


def emit_gate():
    parser = argparse.ArgumentParser()
    parser.add_argument("--event", default=os.environ.get("EVENT_NAME", "schedule"))
    parser.add_argument("--force", action="store_true", default=os.environ.get("FORCE_SNAPSHOT", "false").lower() == "true")
    parser.add_argument("--now", help="Test-only ISO timestamp; normally uses current Chicago time")
    args = parser.parse_args()
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(TZ)
    day = now.astimezone(TZ).date().isoformat()
    snapshot_exists = (STATE / "snapshots" / (day + ".json")).exists()
    marker = attempt_path(day)
    run, state, reason = decide(args.event, now, snapshot_exists, marker.exists(), args.force)
    report_day = (now.astimezone(TZ).date() - timedelta(days=1)).isoformat()
    print("run={}".format("true" if run else "false"))
    print("day={}".format(day))
    print("report_day={}".format(report_day))
    print("gate_state={}".format(state))
    print("::notice title=Snapshot gate::{} — {}".format(state, reason))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("## Snapshot collection gate\n\n**{}** — {}\n\nCapture date: `{}`.\n".format(state, reason, day))


def mark_started(day):
    path = attempt_path(day)
    path.parent.mkdir(parents=True, exist_ok=True)
    value = {"snapshot_date": day, "state": "started", "started_at": datetime.now(TZ).isoformat(),
             "workflow_run_id": os.environ.get("GITHUB_RUN_ID") or None}
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def mark_saved(day, coverage_file):
    path = attempt_path(day)
    value = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"snapshot_date": day}
    value["completed_at"] = datetime.now(TZ).isoformat()
    try:
        coverage = json.loads(Path(coverage_file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        coverage = {}
    platform_details = coverage.get("platforms", {})
    value["platform_statuses"] = {
        name: platform_details.get(name, {}).get("coverage_status",
               platform_details.get(name, {}).get("status", "Missing"))
        for name in EXPECTED_PLATFORMS
    }
    value["coverage_complete"] = all(status == "Complete" for status in value["platform_statuses"].values())
    value["state"] = "snapshot_saved" if value["coverage_complete"] else "snapshot_saved_incomplete"
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def summarize(coverage_file):
    expected = EXPECTED_PLATFORMS
    try:
        coverage = json.loads(Path(coverage_file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        coverage = {}
    platforms = coverage.get("platforms", {})
    incomplete = []
    for name in expected:
        value = platforms.get(name, {})
        status = value.get("coverage_status", value.get("status", "Missing"))
        if status != "Complete":
            incomplete.append((name, status, value.get("coverage_reason", "No collection result was recorded")))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    lines = ["## Snapshot collection result", "", "**{}**".format("COMPLETE" if not incomplete else "INCOMPLETE — snapshot saved with coverage gaps"), ""]
    lines.extend("- {}: {}{}".format(name, status, " — " + reason if reason else "") for name, status, reason in incomplete)
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    for name, status, reason in incomplete:
        print("::warning title=Snapshot coverage::{}: {} — {}".format(name, status, reason))
    if incomplete:
        raise SystemExit("Snapshot saved, but collection was incomplete for: " + ", ".join("{} ({})".format(name, status) for name, status, _ in incomplete))


if __name__ == "__main__":
    command = os.environ.get("SNAPSHOT_GATE_COMMAND", "gate")
    if command == "start":
        mark_started(os.environ["SNAPSHOT_DAY"])
    elif command == "saved":
        mark_saved(os.environ["SNAPSHOT_DAY"], os.environ.get("CONTENT_COLLECTION_STATUS_FILE", "output/collection-status.json"))
    elif command == "summarize":
        summarize(os.environ.get("CONTENT_COLLECTION_STATUS_FILE", "output/collection-status.json"))
    else:
        emit_gate()
