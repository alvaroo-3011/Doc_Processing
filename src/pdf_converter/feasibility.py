"""M0 evidence probe, deliberately separate from the future production CLI."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
import platform
import re
import shutil
import time
import traceback

from . import __version__
from .marker_adapter import MARKER_CONFIG, extract, prepare_model, verify_model
from .storage import asset_name, atomic_bytes, atomic_json, sha256


def walk(block):
    yield block
    for child in block.get("children") or []:
        yield from walk(child)


def source_evidence(pdf: Path) -> dict:
    """Independent text/geometry and raw table candidates, no header inference."""
    import pdfplumber

    pages = []
    with pdfplumber.open(pdf) as document:
        for number, page in enumerate(document.pages, start=1):
            pages.append({
                "page_number": number, "width": page.width, "height": page.height,
                "rotation": page.rotation, "text": page.extract_text() or "",
                "image_regions": [{k: image.get(k) for k in
                    ("x0", "top", "x1", "bottom", "width", "height")}
                    for image in page.images],
                "tables": [{"bbox": list(table.bbox), "rows": table.extract(),
                            "cells": table.cells, "header_assessment": "unknown"}
                           for table in page.find_tables()],
            })
    return {"page_count": len(pages), "pages": pages}


def inspect_marker(raw: dict) -> list[dict]:
    from bs4 import BeautifulSoup

    pages = []
    for page in raw["children"]:
        match = re.fullmatch(r"/page/(\d+)(?:/Page/\d+)?", page["id"])
        if not match:
            raise ValueError(f"Unrecognized Marker page identity: {page['id']}")
        blocks = list(walk(page))
        # Container HTML contains content-ref placeholders; only leaves carry
        # the rendered text. Do not concatenate parent aggregate and child text.
        leaves = [b for b in blocks if not b.get("children")]
        pages.append({
            "page_number": int(match[1]) + 1, "marker_page_id": page["id"],
            "block_counts": dict(Counter(b["block_type"] for b in blocks)),
            "text": "\n".join(BeautifulSoup(b.get("html", ""), "html.parser").get_text(" ", strip=True)
                              for b in leaves),
            "tables": [{"id": b["id"], "block_type": b["block_type"], "bbox": b["bbox"], "html": b["html"]}
                       for b in blocks if b["block_type"] in ("Table", "TableOfContents", "Form")
                       and "<table" in b.get("html", "")],
            "images": [{"block_id": b["id"], "bbox": b["bbox"],
                        "image_ids": list((b.get("images") or {}).keys())}
                       for b in blocks if b.get("images")],
        })
    return pages


def capture_source_images(pdf: Path, destination: Path) -> list[dict]:
    """Independent visual crops of embedded image regions, including missed ones.

    These are rendered page crops, not claims of original image-stream recovery.
    Vector diagrams and unknown crop geometry still require later validation.
    """
    import io
    import pdfplumber

    assets = []
    index = ["# UNVERIFIED source-image inventory", "",
             "Rendered source-page crops; no claim of original image-stream encoding.", ""]
    with pdfplumber.open(pdf) as document:
        for number, page in enumerate(document.pages, start=1):
            if not page.images:
                continue
            for image_number, source_image in enumerate(page.images, start=1):
                bbox = tuple(source_image[k] for k in ("x0", "top", "x1", "bottom"))
                # pdfplumber's crop API rejects regions outside the displayed page.
                # Preserve the error instead of silently clipping/inventing bounds.
                cropped = page.crop(bbox).to_image(resolution=144).original
                stream = io.BytesIO()
                cropped.save(stream, format="PNG")
                relative = f"assets/source-page-{number:03}-image-{image_number:02}.png"
                atomic_bytes(destination / relative, stream.getvalue())
                assets.append({"path": relative, "page_number": number, "bbox": list(bbox),
                               "sha256": sha256(destination / relative), "method": "source-page-region-render"})
                index.extend([f"## PDF page {number}, image region {image_number}", "", f"![]({relative})", ""])
    atomic_bytes(destination / "source-images.md", ("\n".join(index) + "\n").encode("utf-8"))
    return assets


def portable_markdown(text: str, image_names: list[str]) -> str:
    """Make upstream zero-based page markers explicit and asset links portable."""
    text = re.sub(r"(?m)^\{(\d+)\}-{48}$",
                  lambda m: f"<!-- PDF page {int(m[1]) + 1} -->", text)
    for name in image_names:
        asset_name(name)
        text = text.replace(f"]({name})", f"](assets/{name})")
        text = text.replace(f'src="{name}"', f'src="assets/{name}"')
        text = text.replace(f"src='{name}'", f"src='assets/{name}'")
    return "> UNVERIFIED M0 feasibility draft. Extraction fidelity has not passed validation.\n\n" + text


def run_probe(pdf: Path, destination: Path, model_dir: Path) -> Path:
    """Called unchanged from local CLI and the thin Colab notebook.

    A fresh destination is mandatory. One attempt, no automatic retries/resume,
    and no promotion into outputs/. Batch/recovery semantics arrive in M3.
    """
    pdf, destination, model_dir = pdf.resolve(), destination.resolve(), model_dir.resolve()
    if not pdf.is_file() or pdf.suffix.casefold() != ".pdf":
        raise ValueError(f"Expected a readable digital PDF: {pdf}")
    if destination == pdf.parent or pdf.is_relative_to(destination):
        raise ValueError("Evidence destination must not contain the input PDF")
    model_identity = verify_model(model_dir)
    source_hash = sha256(pdf)
    source = source_evidence(pdf)
    if not any(page["text"].strip() for page in source["pages"]):
        raise ValueError("Scanned-only input is unsupported; no model work started")
    destination.mkdir(parents=True, exist_ok=False)
    attempt = destination / "diagnostics" / "attempt-01"
    review = destination / "review"
    attempt.mkdir(parents=True)
    review.mkdir()
    atomic_json(attempt / "source-evidence.json", source)
    import psutil

    ledger = {
        "evidence_version": "m0.1", "app_version": __version__,
        "source": {"filename": pdf.name, "sha256": source_hash,
                   "page_count": source["page_count"]},
        "status": "processing", "attempts": [{"number": 1, "status": "processing"}],
        "started_at": datetime.now(timezone.utc).isoformat(),
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "ram_bytes": psutil.virtual_memory().total,
                        "packages": {d.metadata["Name"]: d.version for d in importlib.metadata.distributions()}},
        "model": model_identity, "config": MARKER_CONFIG,
        "limitations": ["M0 probe, not the independent document-v1 schema",
                        "No calibrated fidelity/table validator; always needs_review",
                        "No OCR; image text/formula/scan coverage requires review",
                        "RSS is a process observation, not a sampled peak"],
    }
    atomic_json(destination / "manifest.json", ledger)
    started = time.perf_counter()
    try:
        ledger["source_image_crops"] = capture_source_images(pdf, review)
        atomic_json(destination / "manifest.json", ledger)
        print(f"Extracting {pdf.name}: {source['page_count']} pages, CPU, OCR/LLM disabled", flush=True)
        evidence = extract(pdf, model_dir)
        atomic_json(attempt / "marker.raw.json", evidence.raw)
        pages = inspect_marker(evidence.raw)
        atomic_json(attempt / "marker-inspection.json", pages)
        assets = []
        for name, data in evidence.images.items():
            target = review / "assets" / asset_name(name)
            atomic_bytes(target, data)
            # Upstream names include the original zero-based page id.
            match = re.search(r"(?:^|_)page_(\d+)_", name)
            assets.append({"path": "assets/" + name, "sha256": sha256(target),
                           "page_number": int(match[1]) + 1 if match else None})
        markdown = portable_markdown(evidence.markdown, list(evidence.images))
        if ledger["source_image_crops"]:
            markdown += "\n\n[Independent source-image inventory](source-images.md)\n"
        atomic_bytes(review / "document.UNVERIFIED.md", markdown.encode("utf-8"))
        shutil.copyfile(pdf, review / "source.pdf")
        ledger["checks"] = {
            "page_ids_accounted": [p["page_number"] for p in pages] == list(range(1, source["page_count"] + 1)),
            "markdown_page_markers": [int(n) for n in re.findall(r"<!-- PDF page (\d+) -->", markdown)],
            "source_preserved": sha256(pdf) == source_hash,
            "review_copy_matches": sha256(review / "source.pdf") == source_hash,
            "assets": assets,
            "marker_table_count": sum(len(p["tables"]) for p in pages),
            "independent_line_table_candidates": sum(len(p["tables"]) for p in source["pages"]),
        }
        ledger["status"] = "needs_review"
        ledger["attempts"][0]["status"] = "needs_review"
    except BaseException as error:
        ledger["status"] = "interrupted" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "failed"
        ledger["attempts"][0]["status"] = ledger["status"]
        ledger["error"] = {"type": type(error).__name__, "message": str(error)}
        atomic_bytes(attempt / "error.txt", traceback.format_exc().encode("utf-8"))
        raise
    finally:
        ledger["source_hash_after"] = sha256(pdf)
        ledger["elapsed_seconds"] = round(time.perf_counter() - started, 3)
        ledger["rss_after_bytes"] = psutil.Process().memory_info().rss
        ledger["finished_at"] = datetime.now(timezone.utc).isoformat()
        atomic_json(destination / "manifest.json", ledger)
    print(f"needs_review: {destination}", flush=True)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare", help="Download the pinned layout model (setup only)")
    prepare.add_argument("--model-dir", type=Path, required=True)
    run = sub.add_parser("run", help="One local, unverified real-PDF probe")
    run.add_argument("pdf", type=Path)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--model-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        print(prepare_model(args.model_dir))
    else:
        run_probe(args.pdf, args.output, args.model_dir)


if __name__ == "__main__":
    main()
