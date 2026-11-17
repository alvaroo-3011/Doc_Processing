"""Translate pinned Marker evidence into document-v1 without losing unknowns."""

import hashlib
import re

from . import __version__
from .config import SCHEMA_VERSION, implementation_identity, profile_identity
from .html_tools import clean_html, compact, soup, text_of
from .models import finding
from .tables import parse_table


TYPES = {
    "Text": "paragraph", "TextInlineMath": "paragraph", "SectionHeader": "heading",
    "ListItem": "list_item", "ListGroup": "container", "TableGroup": "container",
    "FigureGroup": "container", "PictureGroup": "container", "Caption": "caption",
    "Footnote": "footnote", "Reference": "reference", "Bibliography": "reference",
    "Picture": "figure", "Figure": "figure", "PageHeader": "header", "PageFooter": "footer",
    "Equation": "equation", "Code": "code", "Table": "table", "TableOfContents": "table", "Form": "table",
}


def identity(prefix, *parts):
    return prefix + hashlib.sha256("\0".join(map(str, parts)).encode()).hexdigest()[:20]


def scale_bbox(bbox, frame, width, height):
    """Map a displayed Marker page frame into displayed PDF points (top left)."""
    if bbox is None:
        return None
    x, y, right, bottom = frame
    if right <= x or bottom <= y:
        raise ValueError("Invalid page coordinate frame")
    return [(bbox[0] - x) * width / (right - x), (bbox[1] - y) * height / (bottom - y),
            (bbox[2] - x) * width / (right - x), (bbox[3] - y) * height / (bottom - y)]


def normalize(raw: dict, source: dict, source_identity: dict, processing: dict, assets: list[dict]) -> dict:
    findings, pages = [], []
    by_number = {p["page_number"]: p for p in source["pages"]}
    asset_by_key = {a.get("origin_id"): a["id"] for a in assets if a.get("origin_id")}
    for page_index, upstream in enumerate(raw.get("children") or []):
        match = re.fullmatch(r"/page/(\d+)(?:/Page/\d+)?", str(upstream.get("id", "")))
        if not match:
            raise ValueError("Unknown Marker page identity; refusing to invent provenance")
        number = int(match[1]) + 1
        if number not in by_number:
            raise ValueError(f"Marker page {number} has no source page")
        original = by_number[number]
        frame = upstream.get("bbox")
        if not frame:
            raise ValueError("Marker page coordinate frame missing")
        page = {"page_number": number, "page_label": original.get("page_label"),
                "width": original["width"], "height": original["height"],
                "rotation": original.get("rotation", 0), "blocks": []}
        pages.append(page)
        raw_ids = {}

        def visit(node, path, parent=None, list_level=0, list_style=None):
            raw_id = str(node.get("id", ""))
            bid = identity("b-", source_identity["sha256"], number, path, raw_id)
            raw_ids[raw_id] = bid
            kind = TYPES.get(node.get("block_type"), "unknown")
            raw_parsed = soup(node.get("html", ""))
            own_list = raw_parsed.find(["ul", "ol"])
            if own_list:
                list_style = own_list.name == "ol"
            html = clean_html(node.get("html", ""))
            children = node.get("children") or []
            # Containers use content-ref placeholders. Some renderers additionally
            # repeat aggregate HTML: suppress only exact child-content equality.
            if children and compact(text_of(html)) == compact(" ".join(text_of(clean_html(c.get("html", ""))) for c in children)):
                html = ""
            elif children and text_of(html):
                findings.append(finding("CONTAINER_CONTENT_UNCERTAIN", "Parent has independent content; preserved, possible aggregation requires review.",
                                        stage="normalization", page=number, block=bid))
            bbox = scale_bbox(node.get("bbox"), frame, page["width"], page["height"])
            parsed = soup(html)
            heading = parsed.find(re.compile(r"^h[1-6]$"))
            block = {"id": bid, "type": kind, "order": len(page["blocks"]), "parent_id": parent,
                     "source_spans": [{"page_number": number, "bbox": bbox}], "text": text_of(html), "html": html,
                     "heading_level": int(heading.name[1]) if heading else (min(6, max(1, max(map(int, (node.get("section_hierarchy") or {"1": ""}).keys())))) if kind == "heading" else None),
                     "list": {"level": list_level, "ordered": list_style} if kind == "list_item" or node.get("block_type") == "ListGroup" else None,
                     "table": None, "asset_ids": [],
                     "classification": {"confidence": "not_applicable", "reason": "No exclusion classification"}}
            if kind == "list_item":
                block["list"]["ordered"] = list_style
                raw_item = raw_parsed.find("li")
                for cls in (raw_item.get("class", []) if raw_item else []):
                    indent = re.fullmatch(r"list-indent-(\d+)", cls)
                    if indent:
                        block["list"]["level"] = int(indent[1])
                if block["list"]["ordered"] is None:
                    findings.append(finding("LIST_STYLE_UNCERTAIN", "List item retained; ordered/bullet style unknown.", severity="warning", stage="normalization", page=number, block=bid))
            if node.get("block_type") == "ListGroup" and not block["text"]:
                block["html"] = ""  # wrapper is represented by the explicit list payload
            if kind == "unknown":
                findings.append(finding("UNKNOWN_BLOCK_TYPE", "Unknown source block preserved.", stage="normalization", page=number, block=bid, evidence={"engine_type": node.get("block_type")}))
            if kind == "heading" and not heading and block["text"]:
                findings.append(finding("HEADING_LEVEL_UNCERTAIN", "Heading level inferred from engine hierarchy.", severity="warning", stage="normalization", page=number, block=bid))
            if parsed.find("table"):
                block["type"] = "table"
                block["table"], errors = parse_table(html, f"marker:{raw_id}")
                for error in errors:
                    findings.append(finding("TABLE_GRID_UNCERTAIN", error, stage="normalization", page=number, block=bid))
            elif kind == "table":
                block["type"] = "unknown"
                findings.append(finding("TABLE_PAYLOAD_MISSING", "Table-like source block has no grid; text preserved.", stage="normalization", page=number, block=bid))
            for key in node.get("images") or {}:
                if key in asset_by_key:
                    block["asset_ids"].append(asset_by_key[key])
                else:
                    findings.append(finding("IMAGE_PAYLOAD_MISSING", "Engine image has no saved asset.", stage="normalization", page=number, block=bid, evidence={"origin_id": key}))
            if kind in ("footnote", "reference"):
                sup = parsed.find("sup")
                confident = kind == "footnote" and sup is not None and bool(re.fullmatch(r"\d+[a-z]?", sup.get_text(strip=True))) and bbox is not None and bbox[1] >= page["height"] * 0.6
                # Reference labels alone are not sufficient evidence of bibliography.
                block["classification"] = {"confidence": "known" if confident else "uncertain",
                    "reason": "Footnote label + numeric superscript + bottom-page region" if confident else "Engine label alone is ambiguous"}
            page["blocks"].append(block)
            for child_index, child in enumerate(children):
                visit(child, f"{path}.{child_index}", bid, list_level + (1 if kind == "list_item" else 0), list_style)

        for index, node in enumerate(upstream.get("children") or []):
            visit(node, str(index))
        # Caption associations are taken only from explicit engine groups, not
        # guessed by proximity. Empty associations mean unknown, not no caption.
        for container in page["blocks"]:
            if container["type"] != "container":
                continue
            family = {container["id"]}
            for member in page["blocks"]:
                if member["parent_id"] in family:
                    family.add(member["id"])
            captions = [b["id"] for b in page["blocks"] if b["id"] in family and b["type"] == "caption"]
            linked = {aid for b in page["blocks"] if b["id"] in family for aid in b["asset_ids"]}
            for asset in assets:
                if asset["id"] in linked:
                    asset["caption_block_ids"] = list(dict.fromkeys(asset["caption_block_ids"] + captions))
        # Bibliographic entries require a named reference section AND a citation
        # cue; ordinary inline citations or a heading alone are not removed.
        reference_section = False
        for block in page["blocks"]:
            if block["type"] == "heading":
                reference_section = block["text"].strip().casefold() in ("references", "bibliography", "bibliographic references")
            elif reference_section and block["type"] == "paragraph":
                cue = re.search(r"\b10\.\d{4,9}/\S+", block["text"])
                block["type"] = "reference"
                block["classification"] = {"confidence": "known" if cue else "uncertain",
                    "reason": "Named bibliography section with DOI citation cue" if cue else "Bibliography section without confident entry evidence"}
        # Source-image supplements are explicit figures, not invisible attachments.
        for asset in assets:
            if asset["method"] == "source-page-region-render" and asset["source_span"]["page_number"] == number:
                page["blocks"].append({"id": identity("b-", source_identity["sha256"], asset["id"]),
                    "type": "figure", "order": len(page["blocks"]), "parent_id": None,
                    "source_spans": [asset["source_span"]], "text": "", "html": "", "heading_level": None,
                    "list": None, "table": None, "asset_ids": [asset["id"]],
                    "classification": {"confidence": "not_applicable", "reason": "Independent embedded-image region capture"}})
    return {"schema_version": SCHEMA_VERSION, "document_id": source_identity["sha256"], "source": source_identity,
            "processing": {"app_version": __version__, "engine": {"name": "marker-pdf", "version": "2.0.0"},
                           "implementation_sha256": implementation_identity()["sha256"],
                           "model": processing.get("model", {}), "profile": profile_identity(), "attempt": 1,
                           "environment_reference": "diagnostics/environment.json", "settings": processing.get("config", {}),
                           "evidence_origin": processing.get("evidence_origin", "live")},
            "export": {"format": "json", "include_footnotes": True, "include_references": True, "excluded_blocks": []},
            "quality": {"status": "needs_review", "validation_profile": profile_identity()["id"], "findings": findings,
                        "limitation": "Automatic checks are not human verification. This profile is experimental and uncalibrated."},
            "pages": pages, "assets": [{k: v for k, v in a.items() if k != "origin_id"} for a in assets]}
