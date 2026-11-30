import importlib.util
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("handoff", ROOT / "scripts" / "report_file_handoff.py")
handoff = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(handoff)
SEND_SPEC = importlib.util.spec_from_file_location("daily_sender", ROOT / "scripts" / "generate_daily_content_report.py")
sender = importlib.util.module_from_spec(SEND_SPEC)
SEND_SPEC.loader.exec_module(sender)
INTEL_SPEC = importlib.util.spec_from_file_location("daily_intelligence", ROOT / "scripts" / "generate_daily_content_intelligence.py")
intelligence = importlib.util.module_from_spec(INTEL_SPEC)
INTEL_SPEC.loader.exec_module(intelligence)


class DailyReportFileHandoffTests(unittest.TestCase):
    def make_files(self, directory, day=date(2026, 11, 30)):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        pdf = directory / ("10K-Takes-Daily-Content-Intelligence-{}.pdf".format(day.isoformat()))
        # Minimal reportlab-style two-page PDF object fixture for handoff validation.
        pdf.write_bytes(b"%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n2 0 obj << /Type /Page >> endobj\n%%EOF\n")
        json_path = directory / "report.json"
        report = {"reporting_date": day.isoformat(), "performance_date": "2026-11-29",
                  "generated_at": "2026-11-30T06:00:00-06:00",
                  "window": {"start_capture": "2026-11-29T00:05:00-06:00", "end_capture": "2026-11-30T00:05:00-06:00"},
                  "collection_audit": {"status": "complete"}, "measurement_notes": []}
        json_path.write_text(json.dumps(report))
        status = directory / "status.json"
        status.write_text(json.dumps({"state": "ready", "reporting_date": day.isoformat()}))
        return report, json_path, pdf, status

    def test_generator_and_legacy_sender_paths_reproduce_pdf_name_mismatch(self):
        day = date(2026, 11, 30)
        _, generated_json, generated_pdf, _ = intelligence.report_paths(day)
        _, legacy_json, legacy_pdf, _ = sender.report_paths(day)
        self.assertEqual(generated_json, legacy_json)
        self.assertEqual(generated_pdf.name, "10K-Takes-Daily-Content-Intelligence-2026-11-30.pdf")
        self.assertEqual(legacy_pdf.name, "10K_Takes_Daily_Content_Report_2026-11-30.pdf")
        self.assertNotEqual(generated_pdf, legacy_pdf)

    def test_manifest_resolves_same_files_from_different_working_directory(self):
        day = date(2026, 11, 30)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / ".github/content-report-data/reports" / day.isoformat()
            report, json_path, pdf_path, status_path = self.make_files(folder, day)
            with mock.patch.object(handoff, "ROOT", root), mock.patch.object(handoff, "REPORTS", root / ".github/content-report-data/reports"):
                manifest = handoff.create_manifest(day.isoformat(), report, json_path, pdf_path, status_path)
                path = handoff.manifest_path(day)
                path.write_text(json.dumps(manifest))
                outputs_path = root / "github-output.txt"
                with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(outputs_path)}):
                    handoff.write_github_outputs(path, manifest)
                outputs = dict(line.split("=", 1) for line in outputs_path.read_text().splitlines())
                self.assertEqual(outputs["manifest_path"], path.relative_to(root).as_posix())
                self.assertEqual(outputs["pdf_path"], pdf_path.relative_to(root).as_posix())
                self.assertEqual(outputs["json_path"], json_path.relative_to(root).as_posix())
                with tempfile.TemporaryDirectory() as other_cwd:
                    prior = Path.cwd()
                    try:
                        os.chdir(other_cwd)
                        result = handoff.validate_manifest(path, day.isoformat())
                    finally:
                        os.chdir(prior)
            self.assertEqual(result["pdf_path"], pdf_path)
            self.assertEqual(result["json_path"], json_path)
            self.assertEqual(result["page_count"], 2)
            self.assertEqual(manifest["performance_date"], "2026-11-29")

    def test_manifest_rejects_missing_empty_malformed_or_wrong_page_pdf(self):
        day = date(2026, 11, 30)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            report, json_path, pdf_path, status_path = self.make_files(root / "reports" / day.isoformat(), day)
            with mock.patch.object(handoff, "ROOT", root), mock.patch.object(handoff, "REPORTS", root / "reports"):
                manifest = handoff.create_manifest(day.isoformat(), report, json_path, pdf_path, status_path)
                path = handoff.manifest_path(day)
                path.write_text(json.dumps(manifest))
                pdf_path.write_bytes(b"")
                with self.assertRaisesRegex(ValueError, "empty"):
                    handoff.validate_manifest(path, day.isoformat())
                pdf_path.write_bytes(b"not a pdf")
                with self.assertRaisesRegex(ValueError, "complete readable PDF"):
                    handoff.validate_manifest(path, day.isoformat())
                pdf_path.write_bytes(b"%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n%%EOF\n")
                with self.assertRaisesRegex(ValueError, "exactly two pages"):
                    handoff.validate_manifest(path, day.isoformat())

    def test_prepared_payload_uses_manifest_filename_and_does_not_send(self):
        day = date(2026, 11, 30)
        with tempfile.TemporaryDirectory() as tmp:
            _, json_path, pdf_path, _ = self.make_files(tmp, day)
            with mock.patch.dict(os.environ, {"RESEND_API_KEY": "test-key", "DAILY_CONTENT_REPORT_TO": "owner@example.com", "RESEND_FROM": "reports@example.com"}), \
                 mock.patch.object(sender.urllib.request, "urlopen") as send:
                payload, filename, pdf_size, encoded_size, recipients = sender.prepare_delivery_payload(
                    day, pdf_path, json_path, True, pdf_path.name)
                body = json.loads(payload)
                self.assertEqual(body["to"], ["owner@example.com"])
                self.assertEqual(body["subject"], "10K Takes Daily Content Intelligence | November 30, 2026")
                self.assertEqual(body["attachments"][0]["filename"], pdf_path.name)
                self.assertEqual(len(body["attachments"][0]["content"]), encoded_size)
                self.assertEqual(filename, pdf_path.name)
                self.assertEqual(pdf_size, pdf_path.stat().st_size)
                self.assertEqual(recipients, 1)
                send.assert_not_called()

    def test_no_email_preflight_allows_intelligence_with_explicit_missing_snapshot_warning(self):
        day = date(2026, 11, 30)
        with tempfile.TemporaryDirectory() as tmp:
            report_data, json_path, pdf_path, _ = self.make_files(tmp, day)
            report_data["window"] = {"start_capture": None, "end_capture": None}
            report_data["collection_audit"] = {"warning": True, "stale_platforms": ["Facebook"]}
            json_path.write_text(json.dumps(report_data))
            with mock.patch.dict(os.environ, {"RESEND_API_KEY": "test-key", "DAILY_CONTENT_REPORT_TO": "owner@example.com", "RESEND_FROM": "reports@example.com"}), \
                 mock.patch.object(sender.base64, "b64encode", wraps=sender.base64.b64encode) as encode, \
                 mock.patch.object(sender.urllib.request, "urlopen") as send:
                payload, *_ = sender.prepare_delivery_payload(day, pdf_path, json_path, True, pdf_path.name)
                self.assertTrue(encode.called)
                self.assertIn("one or both daily snapshots are missing", json.loads(payload)["text"])
                send.assert_not_called()

    def test_no_email_preflight_blocks_missing_snapshots_without_report_warning(self):
        day = date(2026, 11, 30)
        with tempfile.TemporaryDirectory() as tmp:
            report_data, json_path, pdf_path, _ = self.make_files(tmp, day)
            report_data["window"] = {"start_capture": None, "end_capture": None}
            report_data["collection_audit"] = {"warning": False}
            json_path.write_text(json.dumps(report_data))
            with mock.patch.dict(os.environ, {"RESEND_API_KEY": "test-key", "DAILY_CONTENT_REPORT_TO": "owner@example.com", "RESEND_FROM": "reports@example.com"}), \
                 mock.patch.object(sender.urllib.request, "urlopen") as send:
                with self.assertRaisesRegex(RuntimeError, "explicitly warns about missing collection data"):
                    sender.prepare_delivery_payload(day, pdf_path, json_path, True, pdf_path.name)
                send.assert_not_called()

    def test_legacy_report_still_requires_both_daily_snapshots(self):
        day = date(2026, 11, 30)
        with tempfile.TemporaryDirectory() as tmp:
            report_data, json_path, pdf_path, _ = self.make_files(tmp, day)
            report_data["window"] = {"start_capture": None, "end_capture": None}
            json_path.write_text(json.dumps(report_data))
            with mock.patch.dict(os.environ, {"RESEND_API_KEY": "test-key", "DAILY_CONTENT_REPORT_TO": "owner@example.com", "RESEND_FROM": "reports@example.com"}), \
                 mock.patch.object(sender.urllib.request, "urlopen") as send:
                with self.assertRaisesRegex(RuntimeError, "both daily snapshots are required"):
                    sender.prepare_delivery_payload(day, pdf_path, json_path, False)
                send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
