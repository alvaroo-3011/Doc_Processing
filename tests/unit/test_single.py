"""Single-document lifecycle: no implicit retry, identity safety, durable failures."""

import json
from pathlib import Path

import pytest

from pdf_converter.config import ExportOptions
from pdf_converter.marker_adapter import MarkerEvidence
from pdf_converter.single import convert_document
from pdf_converter.storage import atomic_json, sha256


@pytest.fixture
def fake_single(tmp_path, monkeypatch):
    from pdf_converter import single, marker_adapter
    pdf = tmp_path / "source.PDF"
    pdf.write_bytes(b"original unchanged bytes")
    source = {"page_count": 1, "pages": [{"page_number": 1, "width": 100, "height": 100,
        "rotation": 0, "text": "Evidence", "tables": [], "image_regions": []}]}
    monkeypatch.setattr(single, "collect_source", lambda p: source)
    monkeypatch.setattr(single, "capture_images", lambda *args: ([], []))
    monkeypatch.setattr(marker_adapter, "verify_model", lambda *args: {"revision": "fixture"})
    raw = {"children": [{"id": "/page/0", "bbox": [0, 0, 100, 100], "children": [{
        "id": "/page/0/Text/0", "block_type": "Text", "bbox": [10, 10, 90, 30], "html": "<p>Evidence</p>"}]}]}
    calls = []

    def extract(*args):
        calls.append("extract")
        return MarkerEvidence(raw, "Evidence", {})

    monkeypatch.setattr(marker_adapter, "extract", extract)
    return pdf, tmp_path / "result", tmp_path / "model", source, calls


@pytest.mark.parametrize("fmt", ["json", "markdown"])
def test_real_shared_api_preserves_source_stages_and_records_single_attempt(fake_single, fmt):
    pdf, result, model, source, calls = fake_single
    before = sha256(pdf)
    ledger = convert_document(pdf, result, ExportOptions(fmt), model_dir=model)
    assert calls == ["extract"]
    assert ledger["status"] == "needs_review" and len(ledger["attempts"]) == 1
    assert ledger["checks"]["schema"] and ledger["checks"]["saved_export"]
    assert not (result / "outputs").exists()
    review = result / ledger["artifact_location"]
    assert sha256(pdf) == sha256(review / "source.pdf") == before
    assert len(list(review.glob("document.UNVERIFIED.*"))) == 1
    assert (review / "validation.json").exists()
    for relative, digest in ledger["artifacts"].items():
        assert sha256(result / relative) == digest
    with pytest.raises(FileExistsError):
        convert_document(pdf, result, model_dir=model)
    assert calls == ["extract"]


@pytest.mark.parametrize("error,status", [(RuntimeError("model unavailable"), "failed"), (KeyboardInterrupt(), "interrupted")])
def test_failure_and_interrupt_durable_without_retry(fake_single, monkeypatch, error, status):
    from pdf_converter import marker_adapter
    pdf, result, model, source, calls = fake_single
    def fail(*args):
        calls.append("failed")
        raise error
    monkeypatch.setattr(marker_adapter, "extract", fail)
    with pytest.raises(type(error)):
        convert_document(pdf, result, model_dir=model)
    saved = json.loads((result / "manifest.json").read_text())
    assert saved["status"] == saved["attempts"][0]["status"] == status
    assert calls == ["failed"]
    assert (result / saved["artifact_location"] / "source.pdf").read_bytes() == pdf.read_bytes()
    assert not list(result.glob("review/*/document.*"))
    assert list(result.glob("diagnostics/*/attempt-01/error.txt"))


def test_scanned_only_stops_before_model_work(fake_single):
    pdf, result, model, source, calls = fake_single
    source["pages"][0]["text"] = ""
    saved = convert_document(pdf, result, model_dir=model)
    assert saved["status"] == "unsupported" and calls == []
    assert not list(result.glob("review/*/document.*"))


def test_different_source_cannot_reuse_probe(fake_single, tmp_path):
    pdf, result, model, source, calls = fake_single
    cache = tmp_path / "cache"
    atomic_json(cache / "manifest.json", {"status": "needs_review", "source": {"sha256": "0" * 64}})
    with pytest.raises(ValueError, match="different source"):
        convert_document(pdf, result, evidence_dir=cache)
    assert calls == []
    assert json.loads((result / "manifest.json").read_text())["status"] == "failed"


def test_source_cannot_be_under_output(fake_single):
    pdf, result, model, source, calls = fake_single
    with pytest.raises(ValueError, match="contain"):
        convert_document(pdf, pdf.parent, model_dir=model)
    assert calls == []


def test_invalid_configuration_stops_before_expensive_work():
    with pytest.raises(ValueError): ExportOptions("xml")
    with pytest.raises(TypeError): ExportOptions("json", "false")


def test_recorded_single_cache_reuse_and_tamper_rejection(fake_single, tmp_path):
    pdf, result, model, source, calls = fake_single
    # Real pinned metadata is needed even for a mocked extraction's cache.
    from pdf_converter.marker_adapter import MARKER_CONFIG, MODEL_REPO, MODEL_REVISION
    first = convert_document(pdf, result, model_dir=model)
    processing = result / f'diagnostics/{first["document_key"]}/attempt-01/processing.json'
    atomic_json(processing, {"config": MARKER_CONFIG, "model": {"repo": MODEL_REPO, "revision": MODEL_REVISION}})
    manifest = result / "manifest.json"
    ledger = json.loads(manifest.read_text())
    ledger["artifacts"][processing.relative_to(result).as_posix()] = sha256(processing)
    atomic_json(manifest, ledger)
    second = convert_document(pdf, tmp_path / "cached", evidence_dir=result)
    assert second["status"] == "needs_review" and calls == ["extract"]
    raw = result / f'diagnostics/{first["document_key"]}/attempt-01/marker.raw.json'
    raw.write_text(raw.read_text().replace("Evidence", "Changed"), encoding="utf-8")
    with pytest.raises(ValueError, match="checksum changed"):
        convert_document(pdf, tmp_path / "tampered", evidence_dir=result)
    assert calls == ["extract"]


def test_cached_evidence_is_never_written_into(fake_single, tmp_path):
    pdf, result, model, source, calls = fake_single
    cache = tmp_path / "cache"
    cache.mkdir()
    with pytest.raises(ValueError, match="overlap"):
        convert_document(pdf, cache / "new", evidence_dir=cache)
    assert list(cache.iterdir()) == [] and calls == []
