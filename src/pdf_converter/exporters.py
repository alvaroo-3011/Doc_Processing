"""Both formats render the same selected model; raw evidence is never filtered."""

from copy import deepcopy
from html import escape
import json
import re

from .config import ExportOptions
from .html_tools import clean_html, compact, soup, text_of
from .models import blocks, finding, schema_errors
from .storage import atomic_bytes, sha256
from .tables import parse_table


def select_content(document: dict, options: ExportOptions) -> dict:
    selected = deepcopy(document)
    selected["export"] = {"format": options.format, "include_footnotes": options.include_footnotes,
                          "include_references": options.include_references, "excluded_blocks": []}
    if not options.include_references:
        selected["quality"]["findings"].append(finding("REFERENCE_CLASSIFICATION_LIMIT", "Only confidently identified entries are excluded; ambiguous/cross-page/unlabelled bibliography text remains.", severity="warning", stage="export"))
    excluded = set()
    for block in blocks(selected):
        requested = (block["type"] == "footnote" and not options.include_footnotes or
                     block["type"] == "reference" and not options.include_references)
        if not requested:
            continue
        if block["classification"]["confidence"] == "known":
            excluded.add(block["id"])
            selected["export"]["excluded_blocks"].append({"block_id": block["id"],
                "classification": block["type"], "reason": block["classification"]["reason"]})
        else:
            selected["quality"]["findings"].append(finding("EXCLUSION_AMBIGUOUS", "Requested exclusion is uncertain; content retained.",
                severity="warning", stage="export", page=block["source_spans"][0]["page_number"], block=block["id"]))
    for page in selected["pages"]:
        page["blocks"] = [b for b in page["blocks"] if b["id"] not in excluded]
        for order, block in enumerate(page["blocks"]):
            if block["parent_id"] in excluded:
                block["parent_id"] = None
            block["order"] = order
    for asset in selected["assets"]:
        asset["caption_block_ids"] = [bid for bid in asset["caption_block_ids"] if bid not in excluded]
    removed_anchors = {tag["id"] for b in blocks(document) if b["id"] in excluded
                       for tag in soup(b["html"]).find_all(id=True)}
    for block in blocks(selected):
        parsed = soup(block["html"])
        changed = False
        for link in parsed.find_all("a", href=True):
            if link["href"].startswith("#") and link["href"][1:] in removed_anchors:
                target = link["href"]
                del link["href"]
                changed = True
                selected["quality"]["findings"].append(finding("EXCLUDED_TARGET_LINK_REMOVED", "Citation text retained; link to an excluded target detached.",
                    severity="info", stage="export", block=block["id"], evidence={"target": target}))
        if changed:
            block["html"] = str(parsed)
            if block["table"]:
                for cell in block["table"]["cells"]:
                    parsed_cell = soup(cell["html"])
                    for link in parsed_cell.find_all("a", href=True):
                        if link["href"].startswith("#") and link["href"][1:] in removed_anchors:
                            del link["href"]
                    cell["html"] = str(parsed_cell)
    # Keep every asset: an exclusion cannot discard a figure associated with it.
    return selected


def table_html(table):
    result = ["<table>"]
    for row in range(table["rows"]):
        result.append("<tr>")
        for cell in table["cells"]:
            if cell["row"] != row:
                continue
            tag = "th" if table["header"]["status"] == "known" and row in table["header"]["rows"] else "td"
            result.append(f'<{tag} rowspan="{cell["rowspan"]}" colspan="{cell["colspan"]}">{clean_html(cell["html"])}</{tag}>')
        result.append("</tr>")
    result.append("</table>")
    return "".join(result)


def block_html(block):
    if block["table"] is not None:
        return table_html(block["table"])
    html = clean_html(block["html"])
    if block["type"] == "heading":
        # Preserve inline structure, but use the explicit level in our contract.
        parsed = soup(html)
        tag = parsed.find(re.compile(r"^h[1-6]$"))
        inner = "".join(map(str, tag.contents)) if tag else html
        return f'<h{block["heading_level"]}>{inner}</h{block["heading_level"]}>'
    if block["type"] == "list_item":
        parsed = soup(html)
        item = parsed.find("li")
        inner = "".join(map(str, item.contents)) if item else html
        wrapper = "ol" if block["list"]["ordered"] is True else "ul"
        return f'<{wrapper}><li>{inner}</li></{wrapper}>'
    return html


def markdown_block(block):
    rendered = block_html(block)
    prefix = ""
    if block["type"] == "heading":
        tag = soup(rendered).find(re.compile(r"^h[1-6]$"))
        rendered = "".join(map(str, tag.contents))
        prefix = "#" * block["heading_level"] + " "
    elif block["type"] == "list_item":
        item = soup(rendered).find("li")
        rendered = "".join(map(str, item.contents))
        prefix = "  " * block["list"]["level"]
        prefix += "1. " if block["list"]["ordered"] is True else ("- " if block["list"]["ordered"] is False else "")
    return prefix, rendered


def html_page(page, assets):
    """An HTML island keeps nested lists intact in CommonMark renderers.

    Standalone block comments between Markdown list items break their nesting.
    Records delimit own content only; descendants remain separate, ordered blocks.
    """
    children = {}
    for block in page["blocks"]:
        children.setdefault(block["parent_id"], []).append(block)
    lines = ['<div class="pdf-page-content">']

    def emit_children(parent, depth=0, list_container=False):
        grouped = children.get(parent, [])
        index = 0
        while index < len(grouped):
            child = grouped[index]
            if child["type"] == "list_item" and not list_container:
                style = child["list"]["ordered"]
                tag = "ol" if style is True else "ul"
                lines.append(f"<{tag}>")
                while index < len(grouped) and grouped[index]["type"] == "list_item" and grouped[index]["list"]["ordered"] == style:
                    emit(grouped[index], depth)
                    index += 1
                lines.append(f"</{tag}>")
            else:
                emit(child, depth)
                index += 1

    def emit(block, depth):
        is_list = block["type"] == "container" and block["list"] is not None
        if block["type"] == "list_item":
            tag = "li"
            extra_indent = max(0, block["list"]["level"] - depth) * 2
            lines.append(f'<li data-list-block-id="{block["id"]}" data-list-level="{block["list"]["level"]}" style="margin-left: {extra_indent}em">')
            item = soup(block_html(block)).find("li")
            rendered = "".join(map(str, item.contents))
        else:
            tag = ("ol" if block["list"]["ordered"] is True else "ul") if is_list else "div"
            lines.append(f"<{tag}>")
            rendered = block_html(block)
        lines.extend([f'<!-- block:{block["id"]} html -->', rendered or "<!-- empty-block -->"])
        for aid in block["asset_ids"]:
            lines.append(f'<img src="{assets[aid]["path"]}" alt="">')
        lines.append(f'<!-- /block:{block["id"]} -->')
        emit_children(block["id"], depth + (1 if block["type"] == "list_item" else 0), is_list)
        lines.append(f"</{tag}>")

    emit_children(None)
    lines.append("</div>")
    # No blank lines inside the island: CommonMark must not restart parsing.
    return "\n".join(line for line in lines if line)


def markdown(document):
    quality = document["quality"]
    affected = sorted({f["page_number"] for f in quality["findings"] if f["severity"] == "blocking" and f["page_number"]})
    lines = ["> UNVERIFIED — automatic preservation checks require review."
             if quality["status"] != "validated" else "> Automatic checks passed; not a manual accuracy guarantee.", "",
             f'Source: {escape(json.dumps(document["source"]["filename"], ensure_ascii=False))}',
             f'SHA-256: {document["source"]["sha256"]}',
             f'Schema/export version: {document["schema_version"]}; status: {quality["status"]}; profile: {quality["validation_profile"]}',
             f'Footnotes: {document["export"]["include_footnotes"]}; references: {document["export"]["include_references"]}',
             f'Flagged PDF pages: {", ".join(map(str, affected)) or "see validation.json"}',
             "", "<!-- export-metadata " + json.dumps(document["export"], ensure_ascii=True).replace("--", "\\u002d\\u002d") + " -->", ""]
    assets = {a["id"]: a for a in document["assets"]}
    for page in document["pages"]:
        lines.extend([f'<!-- PDF page {page["page_number"]} -->', f'<a id="pdf-page-{page["page_number"]}"></a>', ""])
        if any(block["list"] is not None for block in page["blocks"]):
            lines.extend([html_page(page, assets), ""])
            continue
        for block in page["blocks"]:
            prefix, rendered = markdown_block(block)
            lines.extend([f'<!-- block:{block["id"]} -->', prefix + rendered])
            for aid in block["asset_ids"]:
                lines.append(f'![]({assets[aid]["path"]})')
            lines.extend([f'<!-- /block:{block["id"]} -->', ""])
    # Any still-unassociated engine asset stays visible, with explicit provenance.
    linked = {a for b in blocks(document) for a in b["asset_ids"]}
    for asset in document["assets"]:
        if asset["id"] not in linked:
            lines.extend([f'Image asset, PDF page {asset["source_span"]["page_number"]}:', f'![]({asset["path"]})', ""])
    return "\n".join(lines) + "\n"


def write_export(document, path):
    data = json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n" if document["export"]["format"] == "json" else markdown(document)
    atomic_bytes(path, data.encode("utf-8"))


def validate_export(document, path):
    """Reopen the actual bytes. Compare content/grids/links, not embedded digests."""
    issues = []
    try:
        data = path.read_text(encoding="utf-8")
        if document["export"]["format"] == "json":
            actual = json.loads(data)
            errors = schema_errors(actual)
            if errors or actual != document:
                issues.append(finding("EXPORT_JSON_MISMATCH", "Saved JSON differs from selected model or schema.", stage="export", evidence={"schema_errors": errors}))
            paths = [a["path"] for a in actual.get("assets", [])]
        else:
            if re.findall(r"<!-- PDF page (\d+) -->", data) != [str(p["page_number"]) for p in document["pages"]]:
                issues.append(finding("EXPORT_PAGE_MISMATCH", "Saved Markdown page accounting differs.", stage="export"))
            records = re.findall(r"<!-- block:(b-[a-f0-9]{20})( html)? -->\n(.*?)\n<!-- /block:\1 -->", data, re.S)
            expected = list(blocks(document))
            if [r[0] for r in records] != [b["id"] for b in expected]:
                issues.append(finding("EXPORT_BLOCK_MISMATCH", "Saved Markdown block identities/order differ.", stage="export"))
            for (bid, html_mode, html), block in zip(records, expected):
                images = re.findall(r"!\[\]\(([^)]+)\)", html)
                html = re.sub(r"!\[\]\([^)]+\)", "", html)
                parsed_body = soup(html)
                for image in parsed_body.find_all("img"):
                    images.append(image.get("src", ""))
                    image.decompose()
                html = str(parsed_body)
                prefix, _ = ("", "") if html_mode else markdown_block(block)
                if not html.startswith(prefix):
                    issues.append(finding("EXPORT_STRUCTURE_MISMATCH", "Saved heading/list level or style differs.", stage="export", block=bid))
                else:
                    html = html[len(prefix):]
                if html_mode and block["type"] == "heading":
                    heading = soup(html).find(re.compile(r"^h[1-6]$"))
                    if not heading or int(heading.name[1]) != block["heading_level"]:
                        issues.append(finding("EXPORT_STRUCTURE_MISMATCH", "Saved heading level differs.", stage="export", block=bid))
                if compact(text_of(html)) != compact(block["text"]):
                    issues.append(finding("EXPORT_TEXT_MISMATCH", "Saved block text differs from selected content.", stage="export", block=bid))
                if block["table"] is not None:
                    reparsed, _ = parse_table(html, "saved-export")
                    keys = ("row", "column", "rowspan", "colspan", "text")
                    values = lambda t: [(tuple(c[k] for k in keys)) for c in t["cells"]]
                    if (reparsed["rows"], reparsed["columns"], values(reparsed)) != (block["table"]["rows"], block["table"]["columns"], values(block["table"])):
                        issues.append(finding("EXPORT_TABLE_MISMATCH", "Saved table grid/cells differ from selected model.", stage="export", block=bid))
                expected_images = [next(a["path"] for a in document["assets"] if a["id"] == aid) for aid in block["asset_ids"]]
                if images != expected_images:
                    issues.append(finding("EXPORT_IMAGE_ASSOCIATION", "Saved image associations differ.", stage="export", block=bid))
            paths = re.findall(r"!\[\]\(([^)]+)\)", data) + [tag.get("src", "") for tag in soup(data).find_all("img")]
            if sorted(paths) != sorted([a["path"] for a in document["assets"] for _ in range(max(1, sum(a["id"] in b["asset_ids"] for b in expected)))]):
                issues.append(finding("EXPORT_ASSET_MISMATCH", "Saved image inventory differs from selected assets.", stage="export"))
            meta = re.search(r"<!-- export-metadata (.*?) -->", data)
            if not meta or json.loads(meta[1]) != document["export"]:
                issues.append(finding("EXPORT_FILTER_MISMATCH", "Saved exclusion log differs.", stage="export"))
            if document["quality"]["status"] == "needs_review" and not data.startswith("> UNVERIFIED"):
                issues.append(finding("EXPORT_STATUS_MISSING", "Draft has no unverified opening notice.", stage="export"))
            parsed = soup(data)
            by_id = {b["id"]: b for b in expected}
            for item in parsed.find_all("li", attrs={"data-list-block-id": True}):
                bid = item["data-list-block-id"]
                block = by_id.get(bid)
                if not block or item.get("data-list-level") != str(block["list"]["level"]):
                    issues.append(finding("EXPORT_LIST_STRUCTURE", "Saved list indentation differs.", stage="export", block=bid))
                    continue
                parent = block["parent_id"]
                while parent and by_id[parent]["type"] != "list_item":
                    parent = by_id[parent]["parent_id"]
                actual_parent = item.find_parent("li", attrs={"data-list-block-id": True})
                if (actual_parent["data-list-block-id"] if actual_parent else None) != parent:
                    issues.append(finding("EXPORT_LIST_STRUCTURE", "Saved list hierarchy differs.", stage="export", block=bid))
            anchors = [tag["id"] for tag in parsed.find_all(id=True)]
            if len(anchors) != len(set(anchors)):
                issues.append(finding("EXPORT_ANCHOR_DUPLICATE", "Saved HTML anchor identities collide.", stage="export"))
            for link in parsed.find_all("a", href=True):
                if link["href"].startswith("#") and link["href"][1:] not in anchors:
                    issues.append(finding("EXPORT_INTERNAL_LINK_BROKEN", "Saved local link has no target.", stage="export", evidence={"href": link["href"]}))
        for relative in paths:
            asset = next((a for a in document["assets"] if a["path"] == relative), None)
            target = (path.parent / relative).resolve()
            if not asset or not target.is_relative_to(path.parent.resolve()) or not target.is_file() or sha256(target) != asset["sha256"]:
                issues.append(finding("EXPORT_ASSET_BROKEN", "Saved export has a missing, changed or unsafe asset.", stage="export", evidence={"path": relative}))
    except (ValueError, OSError, KeyError, TypeError) as error:
        issues.append(finding("EXPORT_UNREADABLE", str(error), stage="export"))
    return issues
