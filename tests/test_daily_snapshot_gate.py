import importlib.util
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("snapshot_gate", ROOT / "scripts" / "daily_snapshot_gate.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


class DailySnapshotGateTests(unittest.TestCase):
    def test_delayed_scheduled_capture_is_allowed_through_six_am_central(self):
        now = datetime(2026, 11, 30, 6, 40, tzinfo=ZoneInfo("America/Chicago"))
        self.assertEqual(gate.decide("schedule", now, False, False),
                         (True, "READY", "No snapshot or prior attempt exists; this run may collect once."))

    def test_capture_after_recovery_window_is_explicitly_skipped(self):
        now = datetime(2026, 11, 30, 7, 0, tzinfo=ZoneInfo("America/Chicago"))
        run, state, _ = gate.decide("schedule", now, False, False)
        self.assertFalse(run)
        self.assertEqual(state, "SKIPPED_OUTSIDE_RECOVERY_WINDOW")

    def test_saved_snapshot_and_incomplete_attempt_prevent_duplicate_api_calls(self):
        now = datetime(2026, 11, 30, 2, 5, tzinfo=ZoneInfo("America/Chicago"))
        self.assertEqual(gate.decide("schedule", now, True, False)[1], "SKIPPED_SNAPSHOT_EXISTS")
        self.assertEqual(gate.decide("schedule", now, False, True)[1], "SKIPPED_PREVIOUS_ATTEMPT")

    def test_dst_transition_uses_chicago_calendar_hour_and_date_guard(self):
        spring_forward = datetime(2026, 3, 8, 3, 5, tzinfo=ZoneInfo("America/Chicago"))
        fall_back_first = datetime(2026, 11, 1, 1, 5, tzinfo=ZoneInfo("America/Chicago"), fold=0)
        fall_back_second = datetime(2026, 11, 1, 1, 5, tzinfo=ZoneInfo("America/Chicago"), fold=1)
        self.assertTrue(gate.decide("schedule", spring_forward, False, False)[0])
        self.assertTrue(gate.decide("schedule", fall_back_first, False, False)[0])
        self.assertFalse(gate.decide("schedule", fall_back_second, False, True)[0])

    def test_explicit_manual_force_allows_an_intentional_recollection(self):
        now = datetime(2026, 11, 30, 11, 0, tzinfo=ZoneInfo("America/Chicago"))
        self.assertTrue(gate.decide("workflow_dispatch", now, True, True, force=True)[0])
        self.assertFalse(gate.decide("workflow_dispatch", now, True, True, force=False)[0])

    def test_snapshot_attempt_persists_real_times_and_platform_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            with mock.patch.object(gate, "STATE", state):
                gate.mark_started("2026-11-30")
                coverage = state / "coverage.json"
                coverage.write_text(json.dumps({"platforms": {"X/Twitter": {"coverage_status": "Partial"}}}))
                gate.mark_saved("2026-11-30", str(coverage))
                result = json.loads((state / "attempts" / "2026-11-30.json").read_text())
            self.assertEqual(result["state"], "snapshot_saved_incomplete")
            self.assertFalse(result["coverage_complete"])
            self.assertTrue(result["started_at"])
            self.assertTrue(result["completed_at"])
            self.assertEqual(result["platform_statuses"]["X/Twitter"], "Partial")
            self.assertEqual(result["platform_statuses"]["Facebook"], "Missing")

    def test_only_all_complete_platform_coverage_is_recorded_as_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            with mock.patch.object(gate, "STATE", state):
                gate.mark_started("2026-11-30")
                coverage = state / "coverage.json"
                coverage.write_text(json.dumps({"platforms": {
                    name: {"coverage_status": "Complete"} for name in gate.EXPECTED_PLATFORMS
                }}))
                gate.mark_saved("2026-11-30", str(coverage))
                result = json.loads((state / "attempts" / "2026-11-30.json").read_text())
            self.assertEqual(result["state"], "snapshot_saved")
            self.assertTrue(result["coverage_complete"])

    def test_incomplete_coverage_is_not_reported_as_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            coverage = Path(tmp) / "coverage.json"
            coverage.write_text(json.dumps({"platforms": {"X/Twitter": {"coverage_status": "Complete"}}}))
            with mock.patch.dict("os.environ", {}, clear=False):
                with self.assertRaisesRegex(SystemExit, "collection was incomplete"):
                    gate.summarize(str(coverage))


if __name__ == "__main__":
    unittest.main()
