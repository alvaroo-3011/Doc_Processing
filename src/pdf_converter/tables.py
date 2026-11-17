"""Table parsing and evidence comparison. No assumed headers or auto-repair."""

from collections import Counter
import re
import unicodedata

from .config import PROFILE
from .html_tools import clean_html, soup, text_of
from .models import finding


def tokens(text):
    text = unicodedata.normalize("NFKC", text)
    # PDF line-wrap whitespace and superscript attachment are not cell content.
    text = re.sub(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])", " ", text)
    return re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE)


def parse_table(html: str, candidate_id: str) -> tuple[dict, list[str]]:
    table = soup(clean_html(html)).find("table")
    if table is None:
        raise ValueError("No table element")
    cells, occupied, errors, proposed_headers = [], set(), [], []
    rows = table.find_all("tr", recursive=True)
    if len(rows) > 2000:
        raise ValueError("Table exceeds safety limit of 2000 rows")
    for row, tr in enumerate(rows):
        col = 0
        for td in tr.find_all(["td", "th"], recursive=False):
            while (row, col) in occupied:
                col += 1
            rs, cs = int(td.get("rowspan", 1)), int(td.get("colspan", 1))
            if rs > 2000 or cs > 2000 or (row + rs) * (col + cs) > 100000:
                raise ValueError("Table span exceeds safety limit")
            if td.name == "th":
                proposed_headers.append(row)
            for r in range(row, row + rs):
                for c in range(col, col + cs):
                    if (r, c) in occupied:
                        errors.append("Overlapping cell spans")
                    occupied.add((r, c))
            cells.append({"row": row, "column": col, "rowspan": rs, "colspan": cs,
                          "text": text_of(str(td)), "html": "".join(map(str, td.contents)),
                          "source_span": None})
            col += cs
    nrows = max([len(rows)] + [c["row"] + c["rowspan"] for c in cells])
    ncols = max([0] + [c["column"] + c["colspan"] for c in cells])
    if any((r, c) not in occupied for r in range(nrows) for c in range(ncols)):
        errors.append("Grid contains unknown/unoccupied positions")
    return {"rows": nrows, "columns": ncols, "cells": cells,
            "header": {"status": "unknown", "rows": [],
                       "evidence": "Engine th tags are proposals, not verified source headers"},
            "span_assessment": "engine_only", "candidate_ids": [candidate_id],
            "proposed_header_rows": sorted(set(proposed_headers)), "continuation_id": None}, errors


def iou(a, b):
    if not a or not b:
        return 0.0
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - intersection
    return intersection / area if area > 0 else 0.0


def compare_tables(page: dict, source: dict) -> tuple[list[dict], list[dict]]:
    """One-to-one regional matching; ambiguous matches are never resolved by order."""
    found, matches = [], []
    marker = [b for b in page["blocks"] if b.get("table") is not None]
    candidates = source.get("tables", [])
    overlaps = [[iou(b["source_spans"][0]["bbox"], c["bbox"]) for c in candidates] for b in marker]
    matched = set()
    for index, block in enumerate(marker):
        kwargs = {"page": page["page_number"], "block": block["id"], "stage": "tables"}
        possible = [j for j, score in enumerate(overlaps[index]) if score >= PROFILE["ambiguous_overlap_minimum"]]
        if len(possible) != 1:
            found.append(finding("TABLE_REGION_AMBIGUOUS" if possible else "TABLE_SOURCE_UNMATCHED",
                                 "No unique independent table region; content elsewhere does not resolve this.",
                                 evidence={"candidate_indexes": possible}, **kwargs))
            continue
        j = possible[0]
        competition = [i for i in range(len(marker)) if overlaps[i][j] >= PROFILE["ambiguous_overlap_minimum"]]
        if len(competition) != 1 or overlaps[index][j] < PROFILE["region_iou_minimum"]:
            found.append(finding("TABLE_REGION_AMBIGUOUS", "Competing or insufficiently overlapping regions.",
                                 evidence={"iou": overlaps[index][j], "competitors": competition}, **kwargs))
            continue
        matched.add(j)
        candidate, table = candidates[j], block["table"]
        cid = f"source-p{page['page_number']}-table-{j + 1}"
        table["candidate_ids"] = list(dict.fromkeys(table["candidate_ids"] + [cid]))
        matches.append({"block_id": block["id"], "candidate_id": cid, "iou": overlaps[index][j]})
        rows = candidate["rows"]
        ncols = max([0] + [len(r) for r in rows])
        if (len(rows), ncols) != (table["rows"], table["columns"]):
            found.append(finding("TABLE_GRID_DISAGREEMENT", "Independent grid dimensions disagree (line fragments are not silently merged).",
                                 evidence={"source": [len(rows), ncols], "normalized": [table["rows"], table["columns"]]}, **kwargs))
        # Compare each column in order, preserving numbers, units, signs and words.
        # This catches swapped columns even when page/table token counts agree.
        for column in range(max(ncols, table["columns"])):
            expected = [t for r in rows if column < len(r) and r[column] is not None for t in tokens(r[column])]
            actual = [t for cell in table["cells"] if cell["column"] == column for t in tokens(cell["text"])]
            if expected != actual:
                missing = Counter(expected) - Counter(actual)
                found.append(finding("TABLE_COLUMN_CONTENT", "Ordered column content differs from independent candidate.",
                                     evidence={"column": column, "missing_tokens": dict(missing),
                                               "source_tokens": len(expected), "normalized_tokens": len(actual)}, **kwargs))
        if (len(rows), ncols) == (table["rows"], table["columns"]):
            for cell in table["cells"]:
                if cell["row"] >= len(rows) or cell["column"] >= len(rows[cell["row"]]):
                    found.append(finding("TABLE_CELL_POSITION", "Cell position is outside the independent candidate.", **kwargs))
                    continue
                value = rows[cell["row"]][cell["column"]]
                if value is None or cell["rowspan"] != 1 or cell["colspan"] != 1:
                    found.append(finding("TABLE_SPAN_UNCERTAIN", "Null source cell or engine span needs source review.", **kwargs))
                elif tokens(value) != tokens(cell["text"]):
                    found.append(finding("TABLE_CELL_CONTENT", "Cell text/order differs at the same row and column.",
                                         evidence={"row": cell["row"], "column": cell["column"],
                                                   "source": value, "normalized": cell["text"]}, **kwargs))
        if table["header"]["status"] == "unknown":
            found.append(finding("TABLE_HEADER_UNCERTAIN", "Header roles have not been verified; no first-row assumption.", **kwargs))
        elif table["header"]["status"] != candidate.get("header_assessment", "unknown"):
            found.append(finding("TABLE_HEADER_UNSUPPORTED", "Asserted header roles are not supported by independent source assessment.", **kwargs))
        if table["span_assessment"] != "source_verified":
            found.append(finding("TABLE_SPAN_UNCERTAIN", "Grid spans are engine observations, not verified source structure.", **kwargs))
    for j, candidate in enumerate(candidates):
        if j not in matched:
            found.append(finding("SOURCE_TABLE_UNMATCHED", "Independent candidate is unresolved (may be a table, text box or diagram).",
                                 stage="tables", page=page["page_number"], evidence={"candidate_index": j, "bbox": candidate["bbox"]}))
    return found, matches
