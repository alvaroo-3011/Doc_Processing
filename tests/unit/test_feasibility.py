"""M0 boundary regressions; no Marker imports or model downloads."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from pdf_converter.feasibility import inspect_marker, portable_markdown
from pdf_converter.storage import asset_name, atomic_json


def test_light_import_does_not_load_model_stack():
    subprocess.run([sys.executable, "-c", "import sys; import pdf_converter.feasibility; "
                    "assert not any(x in sys.modules for x in ('marker', 'torch', 'surya'))"], check=True)


@pytest.mark.parametrize("name", ["../escape.png", "C:/evil.png", "a\\evil.png", "CON.png:stream", "a.png\n", "CON.png", "nul.JPG", "LPT1.webp"])
def test_asset_paths_cannot_escape(name):
    with pytest.raises(ValueError):
        asset_name(name)


def test_explicit_source_pages_and_portable_image_links():
    text = "{0}" + "-" * 48 + "\n\n![x](_page_0_Picture_1.png)\n\n{2}" + "-" * 48
    actual = portable_markdown(text, ["_page_0_Picture_1.png"])
    assert "PDF page 1" in actual and "PDF page 3" in actual
    assert "assets/_page_0_Picture_1.png" in actual
    assert actual.startswith("> UNVERIFIED")


def test_marker_identity_not_enumeration_supplies_original_page():
    raw = {"children": [{"id": "/page/4/Page/0", "block_type": "Page", "html": "parent",
                         "children": [{"id": "x", "block_type": "Text", "html": "<p>leaf</p>"}]}]}
    result = inspect_marker(raw)[0]
    assert result["page_number"] == 5
    assert result["text"] == "leaf"


def test_actual_marker_page_group_has_no_block_id():
    assert inspect_marker({"children": [{"id": "/page/9", "block_type": "Page", "html": ""}]})[0]["page_number"] == 10


def test_unknown_page_identity_fails_instead_of_inventing_page():
    with pytest.raises(ValueError):
        inspect_marker({"children": [{"id": "mystery"}]})


def test_atomic_json_keeps_previous_file_when_serialization_fails(tmp_path):
    target = tmp_path / "manifest.json"
    atomic_json(target, {"status": "processing"})
    with pytest.raises(TypeError):
        atomic_json(target, {"invalid": object()})
    assert json.loads(target.read_text()) == {"status": "processing"}
    assert not list(tmp_path.glob(".pending-*"))


def test_toc_table_payload_is_inspected_without_calling_it_a_data_table():
    raw = {"children": [{"id": "/page/0", "block_type": "Page", "children": [
        {"id": "toc", "block_type": "TableOfContents", "bbox": [0, 0, 1, 1],
         "html": "<table><tr><td>Title</td><td>5</td></tr></table>"}]}]}
    assert inspect_marker(raw)[0]["tables"][0]["block_type"] == "TableOfContents"


@pytest.fixture
def fake_probe(tmp_path, monkeypatch):
    from pdf_converter import feasibility as probe
    pdf = tmp_path / "original.PDF"
    pdf.write_bytes(b"read-only source evidence")
    monkeypatch.setattr(probe, "verify_model", lambda path: {"revision": "fixture"})
    monkeypatch.setattr(probe, "source_evidence", lambda path: {"page_count": 1,
        "pages": [{"text": "source", "tables": []}]})
    monkeypatch.setattr(probe, "capture_source_images", lambda *args: [])
    return probe, pdf, tmp_path / "result", tmp_path / "model"


def test_source_preserved_and_uncertain_output_never_promoted(fake_probe, monkeypatch):
    from pdf_converter.marker_adapter import MarkerEvidence
    probe, pdf, result, model = fake_probe
    before = pdf.read_bytes()
    monkeypatch.setattr(probe, "extract", lambda *args: MarkerEvidence(
        {"children": [{"id": "/page/0", "block_type": "Page", "html": "<p>source</p>"}]},
        "{0}" + "-" * 48 + "\nsource", {}))
    probe.run_probe(pdf, result, model)
    assert pdf.read_bytes() == before == (result / "review/source.pdf").read_bytes()
    assert not (result / "outputs").exists()
    assert (result / "review/document.UNVERIFIED.md").exists()
    assert json.loads((result / "manifest.json").read_text())["status"] == "needs_review"


@pytest.mark.parametrize("error,status", [(RuntimeError("environment failed"), "failed"),
                                         (KeyboardInterrupt(), "interrupted")])
def test_failed_or_interrupted_attempt_is_durable(fake_probe, monkeypatch, error, status):
    probe, pdf, result, model = fake_probe
    def fail(*args):
        raise error
    monkeypatch.setattr(probe, "extract", fail)
    with pytest.raises(type(error)):
        probe.run_probe(pdf, result, model)
    ledger = json.loads((result / "manifest.json").read_text())
    assert ledger["status"] == status
    assert ledger["attempts"] == [{"number": 1, "status": status}]
    assert ledger["source_hash_after"] == ledger["source"]["sha256"]
    assert (result / "diagnostics/attempt-01/error.txt").exists()
    assert not (result / "review/document.UNVERIFIED.md").exists()


def test_existing_workspace_is_never_overwritten(fake_probe, monkeypatch):
    probe, pdf, result, model = fake_probe
    result.mkdir()
    (result / "keep.txt").write_text("existing")
    with pytest.raises(FileExistsError):
        probe.run_probe(pdf, result, model)
    assert (result / "keep.txt").read_text() == "existing"
