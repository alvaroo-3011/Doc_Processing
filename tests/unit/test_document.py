"""Source-backed contracts and adversarial mutations; no model imports/downloads."""

from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import sys

import pytest

from pdf_converter.config import ExportOptions
from pdf_converter.exporters import select_content, validate_export, write_export, table_html
from pdf_converter.html_tools import clean_html, text_of
from pdf_converter.models import schema_errors
from pdf_converter.normalize import identity, normalize, scale_bbox
from pdf_converter.storage import sha256
from pdf_converter.tables import compare_tables, parse_table
from pdf_converter.validation import validate_document


def block(kind="Text", html="<p>Read 10 mg, not −10 µg.</p>", bbox=None, **extra):
    return {"id": "/page/0/" + kind + "/0", "block_type": kind, "html": html,
            "bbox": bbox or [10, 10, 90, 50], "children": None, **extra}


def make_document(nodes=None, text=None, tables=None, assets=None):
    nodes = nodes or [block()]
    source = {"page_count": 1, "pages": [{"page_number": 1, "width": 100, "height": 100,
        "rotation": 0, "text": text if text is not None else " ".join(text_of(clean_html(n["html"])) for n in nodes),
        "tables": tables or [], "image_regions": []}]}
    raw = {"children": [{"id": "/page/0/Page/1", "bbox": [0, 0, 100, 100], "children": nodes}]}
    doc = normalize(raw, source, {"filename": "ü guidance.PDF", "sha256": "a" * 64, "page_count": 1}, {}, assets or [])
    return doc, source


def codes(document, source, directory):
    return {f["code"] for f in validate_document(document, source, directory)["findings"]}


@pytest.mark.parametrize("fmt", ["json", "markdown"])
def test_unicode_roundtrip_structure_page_and_content(tmp_path, fmt):
    doc, source = make_document([block("SectionHeader", "<h2>Ü / Δ Guidance</h2>"),
        block("Text", "<p>Read <b>10 mg</b>, not −10 µg. H<sub>2</sub>O<sup>2</sup> †</p>")])
    doc = select_content(doc, ExportOptions(fmt))
    path = tmp_path / ("document.UNVERIFIED.json" if fmt == "json" else "document.UNVERIFIED.md")
    assert schema_errors(doc) == []
    write_export(doc, path)
    assert validate_export(doc, path) == []
    assert "10 mg" in path.read_text(encoding="utf-8")
    assert "PROFILE_UNCALIBRATED" in codes(doc, source, tmp_path)
    assert "SOURCE_TEXT_LOSS" not in codes(doc, source, tmp_path)


def test_deterministic_ids_and_duplicate_parent_aggregate_not_repeated():
    leaf = block("Text", "<p>Only once</p>")
    parent = block("FigureGroup", "<p>Only once</p>", children=[leaf])
    doc, _ = make_document([parent], text="Only once")
    second, _ = make_document([parent], text="Only once")
    assert doc == second
    assert [b["text"] for b in doc["pages"][0]["blocks"]] == ["", "Only once"]
    assert doc["pages"][0]["blocks"][1]["parent_id"] == doc["pages"][0]["blocks"][0]["id"]


def test_unknown_block_content_never_silently_dropped():
    doc, _ = make_document([block("FutureMarkerType", "<p>Precious unknown text</p>")])
    assert doc["pages"][0]["blocks"][0]["text"] == "Precious unknown text"
    assert "UNKNOWN_BLOCK_TYPE" in {f["code"] for f in doc["quality"]["findings"]}


def test_bad_page_id_rejected_instead_of_fabricating_provenance():
    doc, source = make_document()
    with pytest.raises(ValueError, match="identity"):
        normalize({"children": [{"id": "page mystery"}]}, source, doc["source"], {}, [])


def test_coordinate_scaling_includes_nonzero_origin():
    assert scale_bbox([20, 40, 60, 100], [10, 20, 110, 220], 200, 400) == [20, 40, 100, 160]
    with pytest.raises(ValueError):
        scale_bbox([0, 0, 1, 1], [0, 0, 0, 100], 100, 100)


@pytest.mark.parametrize("mutation,expected", [
    ("page", "PAGE_ACCOUNTING"), ("duplicate", "BLOCK_ID_DUPLICATE"),
    ("parent", "PARENT_REFERENCE"), ("geometry", "BLOCK_GEOMETRY"),
    ("asset", "ASSET_REFERENCE"), ("order", "BLOCK_ORDER"),
    ("text", "SOURCE_TEXT_LOSS"), ("symbol", "SOURCE_TEXT_LOSS"),
])
def test_independent_checks_catch_planted_failures(tmp_path, mutation, expected):
    doc, source = make_document()
    first = doc["pages"][0]["blocks"][0]
    if mutation == "page": doc["pages"] = []
    elif mutation == "duplicate": doc["pages"][0]["blocks"].append(deepcopy(first))
    elif mutation == "parent": first["parent_id"] = first["id"]
    elif mutation == "geometry": first["source_spans"][0]["bbox"][2] = 200
    elif mutation == "asset": first["asset_ids"] = ["missing"]
    elif mutation == "order": first["order"] = 4
    elif mutation == "text": first.update(text="Read 10 mg.", html="<p>Read 10 mg.</p>")
    elif mutation == "symbol": first.update(text=first["text"].replace("−", ""), html=first["html"].replace("−", ""))
    actual = codes(doc, source, tmp_path)
    assert expected in actual or mutation == "page" and "SCHEMA_INVALID" in actual
    assert "validated" != validate_document(doc, source, tmp_path)["status"]


def table_case(html="<table><tr><td>A</td><td>10 mg</td></tr><tr><td>B</td><td>20 µg</td></tr></table>"):
    source_rows = [["A", "10 mg"], ["B", "20 µg"]]
    doc, source = make_document([block("Table", html)], text="A 10 mg B 20 µg",
        tables=[{"bbox": [10, 10, 90, 50], "rows": source_rows}])
    return doc, source


@pytest.mark.parametrize("html", [
    "<table><tr><td>10 mg</td><td>A</td></tr><tr><td>20 µg</td><td>B</td></tr></table>",
    "<table><tr><td>A</td><td>10</td></tr><tr><td>B</td><td>20 µg</td></tr></table>",
    "<table><tr><td>B</td><td>20 µg</td></tr><tr><td>A</td><td>10 mg</td></tr></table>",
])
def test_swapped_columns_cell_loss_and_row_order_are_not_count_success(tmp_path, html):
    doc, source = table_case(html)
    result = codes(doc, source, tmp_path)
    assert "TABLE_COLUMN_CONTENT" in result
    assert "TABLE_CELL_CONTENT" in result


def test_equal_counts_wrong_region_never_match_by_vertical_order():
    doc, source = table_case()
    source["pages"][0]["tables"][0]["bbox"] = [10, 60, 90, 90]
    issues, matches = compare_tables(doc["pages"][0], source["pages"][0])
    assert matches == []
    assert {i["code"] for i in issues} == {"SOURCE_TABLE_UNMATCHED", "TABLE_SOURCE_UNMATCHED"}


def test_multiple_overlapping_candidates_are_ambiguous():
    doc, source = table_case()
    source["pages"][0]["tables"] *= 2
    issues, matches = compare_tables(doc["pages"][0], source["pages"][0])
    assert matches == []
    assert "TABLE_REGION_AMBIGUOUS" in {i["code"] for i in issues}


def test_missing_table_as_prose_is_not_excused_by_page_token_agreement(tmp_path):
    doc, source = table_case()
    b = doc["pages"][0]["blocks"][0]
    b.update(type="paragraph", table=None, html="<p>A 10 mg B 20 µg</p>", text="A 10 mg B 20 µg")
    result = codes(doc, source, tmp_path)
    assert "SOURCE_TEXT_LOSS" not in result
    assert "SOURCE_TABLE_UNMATCHED" in result


@pytest.mark.parametrize("html,dimensions", [
    ("<table><tr><td>A</td><td>B</td></tr><tr><td>C</td><td>D</td></tr></table>", (2, 2)),
    ("<table><tr><td>continued</td><td>5</td></tr></table>", (1, 2)),
    ("<table><tr><td rowspan='2'>A</td><td>B</td></tr><tr><td>C</td></tr></table>", (2, 2)),
])
def test_headerless_continuation_merged_cells_have_no_invented_headers(html, dimensions):
    table, errors = parse_table(html, "fixture")
    assert (table["rows"], table["columns"]) == dimensions
    assert table["header"]["status"] == "unknown" and table["header"]["rows"] == []
    assert "<th" not in table_html(table)
    assert not errors


def test_engine_th_is_proposal_not_source_proof():
    table, _ = parse_table("<table><tr><th>not proven</th></tr></table>", "fixture")
    assert table["proposed_header_rows"] == [0]
    assert table["header"]["status"] == "unknown"
    assert "<th" not in table_html(table)


def test_overlapping_spans_are_reported(tmp_path):
    doc, source = table_case()
    doc["pages"][0]["blocks"][0]["table"]["cells"][0]["colspan"] = 2
    assert "TABLE_CELL_OCCUPANCY" in codes(doc, source, tmp_path)


def test_rotation_crop_unverified_disables_regional_acceptance(tmp_path):
    doc, source = table_case()
    source["pages"][0]["coordinate_metadata"] = {"engine_frame_verified": False}
    validation = validate_document(doc, source, tmp_path)
    assert validation["table_matches"] == []
    assert "COORDINATE_FRAME_UNVERIFIED" in {f["code"] for f in validation["findings"]}


@pytest.mark.parametrize("footnotes,references", [(False, True), (True, False), (False, False)])
def test_exclusions_are_independent_conservative_and_raw_unchanged(tmp_path, footnotes, references):
    nodes = [block("Footnote", "<p><sup>1</sup> Genuine footnote</p>", [10, 80, 90, 90]),
             block("Footnote", "<p>Ambiguous label only</p>", [10, 10, 90, 20]),
             block("SectionHeader", "<h2>References</h2>", [10, 30, 90, 40]),
             block("Text", "<p>Author (2020), doi:10.1234/example.</p>", [10, 45, 90, 55]),
             block("Text", "<p>Ordinary text mentioning 2020 and [1].</p>", [10, 60, 90, 70])]
    doc, _ = make_document(nodes)
    before = deepcopy(doc)
    json_doc = select_content(doc, ExportOptions("json", footnotes, references))
    md_doc = select_content(doc, ExportOptions("markdown", footnotes, references))
    assert doc == before
    text = " ".join(b["text"] for b in json_doc["pages"][0]["blocks"])
    assert ("Genuine footnote" in text) == footnotes
    assert ("10.1234/example" in text) == references
    assert "Ambiguous label only" in text and "Ordinary text" in text
    assert json_doc["export"]["excluded_blocks"] == md_doc["export"]["excluded_blocks"]
    for selected, name in [(json_doc, "draft.json"), (md_doc, "draft.md")]:
        write_export(selected, tmp_path / name)
        assert not validate_export(selected, tmp_path / name)


@pytest.mark.parametrize("fmt", ["json", "markdown"])
def test_reparse_actual_export_detects_content_tampering(tmp_path, fmt):
    doc, _ = table_case()
    selected = select_content(doc, ExportOptions(fmt))
    path = tmp_path / ("draft.json" if fmt == "json" else "draft.md")
    write_export(selected, path)
    path.write_text(path.read_text(encoding="utf-8").replace("10 mg", "10 µg"), encoding="utf-8")
    assert validate_export(selected, path)


def test_markdown_grid_tamper_detected_even_when_all_words_still_present(tmp_path):
    doc, _ = table_case()
    doc = select_content(doc, ExportOptions("markdown"))
    path = tmp_path / "draft.md"
    write_export(doc, path)
    path.write_text(path.read_text(encoding="utf-8").replace('rowspan="1"', 'rowspan="2"', 1), encoding="utf-8")
    assert "EXPORT_TABLE_MISMATCH" in {f["code"] for f in validate_export(doc, path)}


@pytest.mark.parametrize("with_list", [False, True])
def test_images_decode_checksum_links_and_page_associations(tmp_path, with_list):
    from PIL import Image
    data = io.BytesIO()
    Image.new("RGB", (3, 2), "blue").save(data, format="PNG")
    (tmp_path / "assets").mkdir()
    image = tmp_path / "assets/figure.png"
    image.write_bytes(data.getvalue())
    asset = {"id": identity("a-", "figure"), "path": "assets/figure.png", "media_type": "image/png",
             "sha256": sha256(image), "source_span": {"page_number": 1, "bbox": [10, 10, 90, 50]},
             "caption_block_ids": [], "method": "marker-render", "origin_id": "/page/0/Picture/0"}
    nodes = [block("Picture", "", images={"/page/0/Picture/0": "raw"})]
    if with_list:
        nodes.append(block("ListGroup", "<ul></ul>", children=[block("ListItem", "<li>Entry</li>")]))
    doc, source = make_document(nodes, assets=[asset])
    source["pages"][0]["image_regions"] = [{"bbox": [10, 10, 90, 50]}]
    assert "IMAGE_INTEGRITY" not in codes(doc, source, tmp_path)
    assert "SOURCE_IMAGE_MISSING" not in codes(doc, source, tmp_path)
    doc = select_content(doc, ExportOptions("markdown"))
    write_export(doc, tmp_path / "draft.md")
    assert not validate_export(doc, tmp_path / "draft.md")
    image.write_bytes(b"damaged image")
    assert "IMAGE_INTEGRITY" in codes(doc, source, tmp_path)
    assert "EXPORT_ASSET_BROKEN" in {f["code"] for f in validate_export(doc, tmp_path / "draft.md")}


def test_active_html_is_disabled_without_loading_remote_resources():
    html = '<script>bad()</script><p onclick="bad()">keep <a href="javascript:bad()">words</a><img src="https://evil/image.png"></p>'
    safe = clean_html(html)
    assert safe == "<p>keep <a>words</a></p>"


def test_light_single_document_import_does_not_import_models():
    subprocess.run([sys.executable, "-c", "import sys; import pdf_converter.single; "
        "assert not any(x in sys.modules for x in ('marker','surya','torch'))"], check=True)


def test_list_nesting_source_indent_and_heading_levels_survive_markdown(tmp_path):
    nodes = [block("SectionHeader", "<h3>Three</h3>"), block("ListGroup", "<ul><content-ref src='x'></content-ref></ul>", children=[
        block("ListItem", "<li>Outer</li>", children=[block("ListGroup", "<ul></ul>", children=[
            block("ListItem", '<ul><li class="list-indent-2">Inner</li></ul>')])])])]
    doc, _ = make_document(nodes, text="Three Outer Inner")
    items = [b for b in doc["pages"][0]["blocks"] if b["type"] == "list_item"]
    assert [b["list"] for b in items] == [{"level": 0, "ordered": False}, {"level": 2, "ordered": False}]
    doc = select_content(doc, ExportOptions("markdown"))
    path = tmp_path / "draft.md"
    write_export(doc, path)
    assert "<h3>Three</h3>" in path.read_text() and 'data-list-level="2"' in path.read_text()
    assert not validate_export(doc, path)
    # Check rendered CommonMark, not merely indentation characters in a string.
    from markdown_it import MarkdownIt
    from bs4 import BeautifulSoup
    parsed = BeautifulSoup(MarkdownIt().render(path.read_text()), "html.parser")
    inner = next(tag for tag in parsed.find_all("li") if tag.get_text(strip=True) == "Inner")
    assert inner.find_parent("li").get_text(strip=True).startswith("Outer")
    path.write_text(path.read_text().replace('data-list-level="2"', 'data-list-level="0"'), encoding="utf-8")
    assert "EXPORT_LIST_STRUCTURE" in {f["code"] for f in validate_export(doc, path)}


def test_footnote_anchor_and_optional_exclusion_keep_citation_text(tmp_path):
    doc, _ = make_document([
        block("Text", '<p>Evidence<a href="#note-1">1</a></p>'),
        block("Footnote", '<p><span id="note-1"></span><sup>1</sup> Source</p>', [10, 80, 90, 90])])
    for include in (True, False):
        selected = select_content(doc, ExportOptions("markdown", include_footnotes=include))
        path = tmp_path / f"notes-{include}.md"
        write_export(selected, path)
        assert not validate_export(selected, path)
        actual = path.read_text(encoding="utf-8")
        assert "Evidence" in actual and ">1</a>" in actual
        assert ('href="#note-1"' in actual) == include
        assert ('id="note-1"' in actual) == include
    assert 'href="#note-1"' in doc["pages"][0]["blocks"][0]["html"]


def test_explicit_figure_group_caption_association_is_preserved():
    asset = {"id": identity("a-", "fixture"), "path": "assets/figure.png", "media_type": "image/png",
        "sha256": "a" * 64, "source_span": {"page_number": 1, "bbox": [10, 10, 90, 50]},
        "caption_block_ids": [], "method": "marker-render", "origin_id": "/page/0/Picture/0"}
    group = block("FigureGroup", "<content-ref src='picture'></content-ref><content-ref src='caption'></content-ref>", children=[
        block("Picture", "", images={"/page/0/Picture/0": "raw"}), block("Caption", "<p>Source caption</p>")])
    doc, _ = make_document([group], assets=[asset])
    caption = next(b for b in doc["pages"][0]["blocks"] if b["type"] == "caption")
    assert doc["assets"][0]["caption_block_ids"] == [caption["id"]]


def test_asserted_first_row_header_without_source_evidence_is_blocked(tmp_path):
    doc, source = table_case()
    doc["pages"][0]["blocks"][0]["table"]["header"].update(status="known", rows=[0])
    assert "TABLE_HEADER_UNSUPPORTED" in codes(doc, source, tmp_path)


def test_out_of_grid_cell_reports_instead_of_crashing_validator(tmp_path):
    doc, source = table_case()
    doc["pages"][0]["blocks"][0]["table"]["cells"][0]["row"] = 100
    assert {"TABLE_CELL_OCCUPANCY", "TABLE_CELL_POSITION"} <= codes(doc, source, tmp_path)
