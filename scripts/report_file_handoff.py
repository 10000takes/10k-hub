#!/usr/bin/env python3
"""Shared, validated file manifest for Daily Content Intelligence reports."""
import json
import re
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / ".github" / "content-report-data" / "reports"


def manifest_path(report_date):
    return REPORTS / report_date.isoformat() / "manifest.json"


def _relative(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def _resolve_repo_file(value, label):
    path = (ROOT / str(value)).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("{} path escapes the repository".format(label))
    if not path.is_file():
        raise ValueError("{} file is missing: {}".format(label, Path(value).as_posix()))
    size = path.stat().st_size
    if size <= 0:
        raise ValueError("{} file is empty: {}".format(label, Path(value).as_posix()))
    return path, size


def _pdf_page_count(data):
    if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
        raise ValueError("PDF is not a complete readable PDF")
    # ReportLab writes page dictionaries as uncompressed objects. The renderer
    # itself also enforces two pages; this independent check catches truncation
    # and wrong-page artifacts immediately before any email request.
    return len(re.findall(rb"/Type\s*/Page\b", data))


def create_manifest(report_date, report, json_path, pdf_path, status_path):
    day = date.fromisoformat(str(report_date))
    if report.get("reporting_date") != day.isoformat():
        raise ValueError("Generated report date does not match the requested date")
    pdf = Path(pdf_path)
    json_file = Path(json_path)
    status = Path(status_path)
    if not pdf.is_file() or not json_file.is_file():
        raise ValueError("Generated JSON or PDF is missing")
    pdf_bytes = pdf.read_bytes()
    pages = _pdf_page_count(pdf_bytes)
    if pages != 2:
        raise ValueError("Generated report PDF has {} pages; expected 2".format(pages))
    json_bytes = json_file.read_bytes()
    if not json_bytes:
        raise ValueError("Generated report JSON is empty")
    return {
        "schema_version": 1,
        "generation_status": "validated",
        "report_date": day.isoformat(),
        "performance_date": report.get("performance_date"),
        "generated_at": report.get("generated_at"),
        "pdf": {"filename": pdf.name, "path": _relative(pdf), "pages": pages, "bytes": len(pdf_bytes)},
        "json": {"filename": json_file.name, "path": _relative(json_file), "bytes": len(json_bytes)},
        "status": {"path": _relative(status)},
    }


def validate_manifest(manifest_file, expected_date):
    manifest_path_value = Path(manifest_file)
    path = manifest_path_value if manifest_path_value.is_absolute() else ROOT / manifest_path_value
    path = path.resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError("Report manifest is missing or outside the repository")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    day = date.fromisoformat(str(expected_date))
    if manifest.get("schema_version") != 1 or manifest.get("generation_status") != "validated":
        raise ValueError("Report manifest does not show successful validation")
    if manifest.get("report_date") != day.isoformat():
        raise ValueError("Manifest report date does not match the requested delivery date")
    expected_performance_date = (day - timedelta(days=1)).isoformat()
    if manifest.get("performance_date") != expected_performance_date:
        raise ValueError("Manifest performance date does not match the prior day")
    pdf_meta, json_meta = manifest.get("pdf", {}), manifest.get("json", {})
    expected_pdf = "10K-Takes-Daily-Content-Intelligence-{}.pdf".format(day.isoformat())
    expected_json = "report.json"
    if pdf_meta.get("filename") != expected_pdf or json_meta.get("filename") != expected_json:
        raise ValueError("Manifest filenames do not match the report date")
    pdf_path, pdf_size = _resolve_repo_file(pdf_meta.get("path", ""), "PDF")
    json_path, json_size = _resolve_repo_file(json_meta.get("path", ""), "JSON")
    status_path, _ = _resolve_repo_file(manifest.get("status", {}).get("path", ""), "Delivery status")
    pdf_bytes = pdf_path.read_bytes()
    pages = _pdf_page_count(pdf_bytes)
    if pages != 2 or pdf_meta.get("pages") != 2:
        raise ValueError("PDF validation failed: expected exactly two pages")
    if pdf_meta.get("bytes") != pdf_size or json_meta.get("bytes") != json_size:
        raise ValueError("Report file sizes differ from the generation manifest")
    report = json.loads(json_path.read_text(encoding="utf-8"))
    if report.get("reporting_date") != day.isoformat() or report.get("performance_date") != expected_performance_date:
        raise ValueError("Report JSON dates do not match the manifest")
    if not isinstance(report.get("collection_audit"), dict):
        raise ValueError("Report collection audit is missing")
    status = json.loads(status_path.read_text(encoding="utf-8"))
    return {"manifest": manifest, "pdf_path": pdf_path, "json_path": json_path,
            "status_path": status_path, "pdf_size": pdf_size, "json_size": json_size,
            "page_count": pages, "report": report, "status": status,
            "manifest_path": path}


def write_github_outputs(manifest_file, manifest):
    """Expose validated manifest paths to subsequent steps and artifact upload."""
    import os
    output = os.environ.get("GITHUB_OUTPUT")
    if not output:
        return
    values = {
        "manifest_path": _relative(manifest_file),
        "pdf_path": manifest["pdf"]["path"],
        "json_path": manifest["json"]["path"],
    }
    with open(output, "a", encoding="utf-8") as stream:
        for key, value in values.items():
            if "\n" in value or "\r" in value:
                raise ValueError("Invalid workflow output path")
            stream.write("{}={}\n".format(key, value))


def log_validation(result, cwd=None):
    """Log filenames, sizes, and checks only; never report contents or secrets."""
    root = ROOT
    current = Path(cwd or Path.cwd()).resolve()
    try:
        safe_cwd = current.relative_to(root).as_posix() or "."
    except ValueError:
        safe_cwd = "outside-repository"
    print("Handoff diagnostics: cwd={} manifest={}".format(
        safe_cwd, result["manifest_path"].relative_to(root).as_posix()))
    print("PDF: exists=true readable=true pages={} bytes={} path={}".format(
        result["page_count"], result["pdf_size"], result["pdf_path"].relative_to(root).as_posix()))
    print("JSON: exists=true readable=true bytes={} path={}".format(
        result["json_size"], result["json_path"].relative_to(root).as_posix()))
