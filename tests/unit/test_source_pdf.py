"""Actual synthetic PDF extraction, plus planted corruption in normalized data."""

from pathlib import Path
import runpy

import pytest

from pdf_converter.normalize import normalize
from pdf_converter.source import capture_images, collect_source
from pdf_converter.storage import sha256
from pdf_converter.validation import validate_document


@pytest.fixture
def digital_pdf(tmp_path):
    factory = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/create_synthetic_fixture.py"))
    pdf = tmp_path / "known.PDF"
    pdf.write_bytes(factory["fixture_bytes"]())
    return pdf


def test_real_pdf_text_tables_images_crop_rotation_and_source_preservation(digital_pdf, tmp_path):
    import pypdfium2 as pdfium
    before = sha256(digital_pdf)
    source = collect_source(digital_pdf)
    assert source["page_count"] == 5
    assert [(p["width"], p["height"]) for p in source["pages"]] == [(300, 200), (280, 170), (200, 300), (300, 200), (200, 300)]
    assert [p["rotation"] for p in source["pages"]] == [0, 0, 90, 180, 270]
    assert source["pages"][0]["tables"][0]["rows"] == [["A", "10 mg"], ["B", "20 mg"]]
    assert "-10 mg" in source["pages"][0]["text"]
    assert [p["coordinate_metadata"]["engine_frame_verified"] for p in source["pages"]] == [True, False, False, False, False]
    with pdfium.PdfDocument(digital_pdf) as rendered:
        assert [page.get_size() for page in rendered] == [(p["width"], p["height"]) for p in source["pages"]]
    assets, errors = capture_images(digital_pdf, source, tmp_path / "images")
    assert not errors and len(assets) == 5
    for p in source["pages"]:
        for word in p["words"]:
            x0, top, x1, bottom = word["bbox"]
            assert 0 <= x0 <= x1 <= p["width"] and 0 <= top <= bottom <= p["height"]
    assert sha256(digital_pdf) == before


def test_real_pdf_cell_unit_loss_cannot_pass(digital_pdf, tmp_path):
    source = collect_source(digital_pdf)
    raw = {"children": [{"id": "/page/0", "bbox": [0, 0, 300, 200], "children": [
        {"id": "/page/0/Table/0", "block_type": "Table", "bbox": [20, 40, 280, 120],
         "html": "<table><tr><td>A</td><td>10</td></tr><tr><td>B</td><td>20 mg</td></tr></table>"}]}]}
    doc = normalize(raw, source, {"filename": digital_pdf.name, "sha256": sha256(digital_pdf), "page_count": 5}, {}, [])
    result = validate_document(doc, source, tmp_path)
    codes = {f["code"] for f in result["findings"]}
    assert {"PAGE_ACCOUNTING", "SOURCE_TEXT_LOSS", "TABLE_COLUMN_CONTENT", "TABLE_CELL_CONTENT", "SOURCE_IMAGE_MISSING"} <= codes
    assert result["status"] == "needs_review"
