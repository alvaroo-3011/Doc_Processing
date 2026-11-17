"""Notebook boundary regressions. No heavy imports, network or models."""

import hashlib
import json
from pathlib import Path
import zipfile

import pytest

from pdf_converter.colab import create_download, run_once
from pdf_converter.config import ExportOptions
from pdf_converter.storage import atomic_bytes, atomic_json, sha256


@pytest.fixture
def session(tmp_path, monkeypatch):
    root = tmp_path / "session"
    pdf = root / "inputs/guidance.PDF"
    atomic_bytes(pdf, b"unchanged PDF fixture bytes")
    calls = []
    def convert(pdf, result, options, **kwargs):
        calls.append(options)
        location = "review/document-fixture"
        target = result / location / "document.UNVERIFIED.md"
        atomic_bytes(target, b"> UNVERIFIED\nfixture")
        atomic_bytes(result / location / "source.pdf", pdf.read_bytes())
        atomic_json(result / location / "issues.json", {"findings": [{"severity": "blocking", "page_number": 2}]})
        manifest = {"status": "needs_review", "source": {"filename": pdf.name, "sha256": sha256(pdf)},
            "options": vars(options), "artifact_location": location, "finding_counts": {"PROFILE_UNCALIBRATED": 1},
            "artifacts": {p.relative_to(result).as_posix(): sha256(p) for p in result.rglob("*") if p.is_file()}}
        atomic_json(result / "manifest.json", manifest)
        return manifest
    monkeypatch.setattr("pdf_converter.single.convert_document", convert)
    return root, pdf, calls


def test_run_once_and_saved_artifact_verification(session):
    root, pdf, calls = session
    first = run_once(root, pdf, ExportOptions("markdown"), model_dir=root / "models")
    manifest = (root / "result/manifest.json").read_bytes()
    second = run_once(root, pdf, ExportOptions("markdown"), model_dir=root / "models")
    assert len(calls) == 1 and second["reused_saved_result"]
    assert first["status"] == "needs_review" and first["flagged_pdf_pages"] == [2]
    assert (root / "result/manifest.json").read_bytes() == manifest
    assert (root / "result/report.md").read_text().startswith("# Single-PDF")
    target = root / "result/review/document-fixture/document.UNVERIFIED.md"
    target.write_text("tampered")
    with pytest.raises(RuntimeError, match="missing or changed"):
        run_once(root, pdf, ExportOptions("markdown"), model_dir=root / "models")
    assert len(calls) == 1


@pytest.mark.parametrize("mutation", ["pdf", "format", "footnotes", "references"])
def test_changed_request_never_overwrites_or_retries(session, mutation):
    root, pdf, calls = session
    run_once(root, pdf, ExportOptions(), model_dir=root / "models")
    before = (root / "operation.json").read_bytes()
    options = ExportOptions()
    if mutation == "pdf": pdf.write_bytes(b"different source")
    elif mutation == "format": options = ExportOptions("markdown")
    elif mutation == "footnotes": options = ExportOptions(include_footnotes=False)
    elif mutation == "references": options = ExportOptions(include_references=False)
    with pytest.raises(RuntimeError, match="different PDF"):
        run_once(root, pdf, options, model_dir=root / "models")
    assert (root / "operation.json").read_bytes() == before and len(calls) == 1


@pytest.mark.parametrize("error,status", [(ValueError("corrupt input"), "failed"), (KeyboardInterrupt(), "interrupted")])
def test_failure_before_manifest_is_downloadable_and_not_retried(session, monkeypatch, error, status):
    root, pdf, calls = session
    def fail(*args, **kwargs):
        calls.append("failed")
        raise error
    monkeypatch.setattr("pdf_converter.single.convert_document", fail)
    with pytest.raises(type(error)):
        run_once(root, pdf, ExportOptions(), model_dir=root / "models")
    assert not (root / "result/manifest.json").exists()
    saved = run_once(root, pdf, ExportOptions(), model_dir=root / "models")
    assert saved["status"] == status and saved["reused_saved_result"] and calls == ["failed"]
    archive = create_download(root)
    with zipfile.ZipFile(archive) as z:
        assert z.read("review/input-source.pdf") == pdf.read_bytes()
        assert json.loads(z.read("report.json"))["status"] == status


def test_unfinished_operation_does_not_launch_worker_or_claim_completion(session):
    root, pdf, calls = session
    run_once(root, pdf, ExportOptions(), model_dir=root / "models")
    operation = root / "operation.json"
    record = json.loads(operation.read_text())
    record["status"] = "processing"
    atomic_json(operation, record)
    before = operation.read_bytes()
    result = run_once(root, pdf, ExportOptions(), model_dir=root / "models")
    assert result["status"] == "processing_or_interrupted" and len(calls) == 1
    assert operation.read_bytes() == before


def test_existing_unowned_result_is_not_overwritten(session):
    root, pdf, calls = session
    (root / "result").mkdir()
    with pytest.raises(RuntimeError, match="without a notebook operation"):
        run_once(root, pdf, ExportOptions(), model_dir=root / "models")
    assert calls == [] and not (root / "operation.json").exists()


def test_archive_allowlist_hashes_unique_name_and_setup_failure(session):
    root, pdf, calls = session
    run_once(root, pdf, ExportOptions(), model_dir=root / "models")
    for relative in ("models/weights.pth", "worker/secrets.env", "result/_work/draft.txt", "inputs/unused.pdf"):
        atomic_bytes(root / relative, b"do not export")
    health = root.parent / "runtime-check.json"
    atomic_json(health, {"status": "passed"})
    first, second = create_download(root, health), create_download(root, health)
    assert first != second and first.is_file() and second.is_file()
    with zipfile.ZipFile(first) as z:
        assert z.testzip() is None
        assert not any(any(part in name for part in ("models", "worker", "_work", "unused.pdf")) for name in z.namelist())
        index = json.loads(z.read("archive-index.json"))
        assert set(index["files"]) == set(z.namelist()) - {"archive-index.json"}
        for name, digest in index["files"].items():
            assert hashlib.sha256(z.read(name)).hexdigest() == digest
        assert "diagnostics/colab-operation.json" in z.namelist()


def test_download_before_pdf_can_export_only_runtime_diagnostics(tmp_path):
    root = tmp_path / "session"
    root.mkdir()
    health = tmp_path / "runtime-check.json"
    atomic_json(health, {"status": "failed", "error": {"message": "_slice"}})
    with zipfile.ZipFile(create_download(root, health)) as z:
        assert set(z.namelist()) == {"diagnostics/runtime-check.json", "archive-index.json"}
    with pytest.raises(ValueError, match="No results"):
        create_download(root)


def test_symlinked_root_is_rejected_before_reading(session, monkeypatch):
    root, pdf, calls = session
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda p: p == root / "result" or original(p))
    with pytest.raises(ValueError, match="symlink"):
        create_download(root)


def test_source_filename_is_inert_in_readable_report(tmp_path):
    from pdf_converter.colab import _summary
    operation = {"status": "failed", "request": {"source": {"filename": '<img src="https://example.invalid/x" onerror="bad()">.pdf',
                  "sha256": "a" * 64}, "options": vars(ExportOptions())}}
    _summary(tmp_path, operation)
    report = (tmp_path / "result/report.md").read_text(encoding="utf-8")
    assert "<img" not in report and "&lt;img" in report

