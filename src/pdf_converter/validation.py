"""Independent preservation checks; provisional heuristics cannot certify accuracy."""

from collections import Counter

from .config import profile_identity
from .html_tools import soup, text_of
from .models import blocks, finding, schema_errors
from .storage import sha256
from .tables import compare_tables, iou, tokens


def validate_document(document: dict, source: dict, package_dir) -> dict:
    issues = list(document["quality"]["findings"])
    matches = []
    errors = schema_errors(document)
    for error in errors:
        issues.append(finding("SCHEMA_INVALID", error, stage="structure"))
    if errors:
        return {"status": "needs_review", "profile": profile_identity(), "findings": issues, "table_matches": matches}
    numbers = [p["page_number"] for p in document["pages"]]
    if numbers != list(range(1, source["page_count"] + 1)) or document["source"]["page_count"] != source["page_count"]:
        issues.append(finding("PAGE_ACCOUNTING", "Pages missing, duplicated or reordered.", evidence={"actual": numbers, "expected_count": source["page_count"]}))
    if document["document_id"] != document["source"]["sha256"]:
        issues.append(finding("SOURCE_IDENTITY", "Document identity differs from source hash."))
    if document["processing"]["profile"] != profile_identity() or document["quality"]["validation_profile"] != profile_identity()["id"]:
        issues.append(finding("PROFILE_IDENTITY", "Document profile differs from the validator's versioned policy."))
    all_blocks = list(blocks(document))
    anchors = [tag["id"] for b in all_blocks for tag in soup(b["html"]).find_all(id=True)]
    if len(anchors) != len(set(anchors)):
        issues.append(finding("HTML_ANCHOR_DUPLICATE", "Preserved HTML anchors are not unique."))
    for b in all_blocks:
        for link in soup(b["html"]).find_all("a", href=True):
            if link["href"].startswith("#") and link["href"][1:] not in anchors:
                issues.append(finding("HTML_INTERNAL_LINK_BROKEN", "Preserved link has no known target.", block=b["id"], evidence={"href": link["href"]}))
    ids = [b["id"] for b in all_blocks]
    if len(ids) != len(set(ids)):
        issues.append(finding("BLOCK_ID_DUPLICATE", "Block identities are not unique."))
    asset_ids = [a["id"] for a in document["assets"]]
    if len(asset_ids) != len(set(asset_ids)) or len({a["path"].casefold() for a in document["assets"]}) != len(asset_ids):
        issues.append(finding("ASSET_ID_DUPLICATE", "Asset identities/paths collide."))
    sources = {p["page_number"]: p for p in source["pages"]}
    for page in document["pages"]:
        number = page["page_number"]
        if number not in sources:
            continue
        original = sources[number]
        coordinate_verified = original.get("coordinate_metadata", {}).get("engine_frame_verified", True)
        if not coordinate_verified:
            issues.append(finding("COORDINATE_FRAME_UNVERIFIED", "Crop/rotation alignment with Marker has not been verified; regional table matching disabled.", page=number))
        if (page["width"], page["height"], page["rotation"]) != (original["width"], original["height"], original.get("rotation", 0)):
            issues.append(finding("PAGE_GEOMETRY", "Displayed PDF page dimensions/rotation differ.", page=number))
        if [b["order"] for b in page["blocks"]] != list(range(len(page["blocks"]))):
            issues.append(finding("BLOCK_ORDER", "Page block order is not contiguous.", page=number))
        positions = {b["id"]: i for i, b in enumerate(page["blocks"])}
        for index, block in enumerate(page["blocks"]):
            kwargs = {"page": number, "block": block["id"]}
            parent = block["parent_id"]
            if parent and (parent not in positions or positions[parent] >= index):
                issues.append(finding("PARENT_REFERENCE", "Parent absent, cyclic, or after its child.", **kwargs))
            for span in block["source_spans"]:
                bbox = span["bbox"]
                if span["page_number"] != number or bbox and not (0 <= bbox[0] <= bbox[2] <= page["width"] + 0.01 and 0 <= bbox[1] <= bbox[3] <= page["height"] + 0.01):
                    issues.append(finding("BLOCK_GEOMETRY", "Source span lies outside its displayed page.", **kwargs))
                if bbox is None:
                    issues.append(finding("BLOCK_GEOMETRY_UNKNOWN", "Source region unavailable.", **kwargs))
            if text_of(block["html"]) != block["text"]:
                issues.append(finding("BLOCK_TEXT_HTML", "Text and inert HTML disagree.", **kwargs))
            if any(a not in asset_ids for a in block["asset_ids"]):
                issues.append(finding("ASSET_REFERENCE", "Block refers to an unknown image.", **kwargs))
            table = block["table"]
            if table:
                if not table["rows"] or not table["columns"] or not table["cells"]:
                    issues.append(finding("TABLE_EMPTY", "Table grid is empty; raw evidence retained.", **kwargs))
                occupied = set()
                for cell in table["cells"]:
                    if text_of(cell["html"]) != cell["text"]:
                        issues.append(finding("TABLE_CELL_HTML", "Cell text and HTML disagree.", **kwargs))
                    for row in range(cell["row"], cell["row"] + cell["rowspan"]):
                        for col in range(cell["column"], cell["column"] + cell["colspan"]):
                            if (row, col) in occupied or row >= table["rows"] or col >= table["columns"]:
                                issues.append(finding("TABLE_CELL_OCCUPANCY", "Overlapping or out-of-grid cells.", **kwargs))
                            occupied.add((row, col))
                if len(occupied) != table["rows"] * table["columns"]:
                    issues.append(finding("TABLE_CELL_OCCUPANCY", "Unaccounted grid positions.", **kwargs))
                if table["header"]["status"] != "known" and table["header"]["rows"]:
                    issues.append(finding("TABLE_HEADER_ASSUMPTION", "Unknown/headerless table has asserted header rows.", **kwargs))
                if any(row >= table["rows"] for row in table["header"]["rows"]):
                    issues.append(finding("TABLE_HEADER_RANGE", "Header row is outside the table.", **kwargs))
                # Source-region words complement line-table candidates; a missing
                # table is not hidden by the same words elsewhere on the page.
                bbox = block["source_spans"][0]["bbox"]
                words = [w["text"] for w in original.get("words", []) if bbox and
                         bbox[0] <= (w["bbox"][0] + w["bbox"][2]) / 2 <= bbox[2] and
                         bbox[1] <= (w["bbox"][1] + w["bbox"][3]) / 2 <= bbox[3]]
                missing = Counter(tokens(" ".join(words))) - Counter(tokens(block["text"]))
                if missing:
                    issues.append(finding("TABLE_REGION_TEXT_LOSS", "Source-region text is missing from this table.", evidence={"missing_tokens": dict(missing)}, **kwargs))
        expected = Counter(tokens(original["text"]))
        actual = Counter(tokens(" ".join(b["text"] for b in page["blocks"])))
        missing, extra = expected - actual, actual - expected
        if "\ufffd" in original["text"] or any("\ufffd" in b["text"] for b in page["blocks"]):
            issues.append(finding("TEXT_ENCODING_UNCERTAIN", "Replacement characters appear in source/extraction text; intended characters cannot be inferred.", page=number))
        if missing:
            issues.append(finding("SOURCE_TEXT_LOSS", "Independent page text has missing tokens (including counts/punctuation); review required.", page=number,
                                 evidence={"missing_tokens": dict(missing), "missing_count": sum(missing.values()), "source_count": sum(expected.values())}))
        if extra:
            issues.append(finding("SOURCE_TEXT_EXTRA", "Output contains extra/duplicated tokens or extractor tokenization differences.", severity="warning", page=number,
                                 evidence={"extra_tokens": dict(extra), "extra_count": sum(extra.values())}))
        if not original["text"].strip() and original.get("image_regions"):
            issues.append(finding("IMAGE_TEXT_UNTESTED", "Image-only page content is preserved visually, not transcribed; OCR disabled.", page=number))
        table_issues, table_matches = compare_tables(page, original) if coordinate_verified else ([], [])
        issues.extend(table_issues)
        matches.extend(table_matches)
        for region in original.get("image_regions", []):
            bbox = region.get("bbox") or [region[k] for k in ("x0", "top", "x1", "bottom")]
            if not any(a["source_span"]["page_number"] == number and iou(a["source_span"]["bbox"], bbox) >= 0.99 for a in document["assets"]):
                issues.append(finding("SOURCE_IMAGE_MISSING", "An embedded source image region has no matching saved visual asset.", page=number, evidence={"bbox": bbox}))
    for asset in document["assets"]:
        relative = asset["path"]
        target = (package_dir / relative).resolve()
        if not target.is_relative_to(package_dir.resolve()) or not target.is_file() or sha256(target) != asset["sha256"]:
            issues.append(finding("IMAGE_INTEGRITY", "Image missing, changed, or outside package.", evidence={"path": relative}))
        else:
            try:
                from PIL import Image
                with Image.open(target) as image:
                    image.verify()
            except (OSError, ValueError) as error:
                issues.append(finding("IMAGE_UNREADABLE", str(error), evidence={"path": relative}))
        if asset["source_span"]["page_number"] not in sources:
            issues.append(finding("ASSET_PAGE_REFERENCE", "Image refers to a nonexistent page."))
        if any(b not in ids for b in asset["caption_block_ids"]):
            issues.append(finding("CAPTION_REFERENCE", "Image refers to a nonexistent caption block."))
    issues.append(finding("PROFILE_UNCALIBRATED", profile_identity()["limitation"], stage="profile"))
    issues.append(finding("VECTOR_FIGURE_COVERAGE_UNTESTED", "Embedded-region images are accounted for; vector/formula interpretation is not proven.", severity="warning", stage="profile"))
    return {"status": "needs_review", "profile": profile_identity(), "findings": issues, "table_matches": matches}
