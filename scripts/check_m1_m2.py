"""Opt-in source-backed regression: normalize cached models, check actual exports.

Uses two development PDFs, never the held-out set or new model extraction.
Every destination must be fresh. Writes auditable findings, not accuracy scores.
"""

import argparse
from pathlib import Path
import socket

from pdf_converter.config import ExportOptions, implementation_identity
from pdf_converter.exporters import select_content, validate_export
from pdf_converter.models import schema_errors
from pdf_converter.single import convert_document, _read_json
from pdf_converter.storage import atomic_json, sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf-dir", type=Path, required=True)
    parser.add_argument("--manual-evidence", type=Path, required=True)
    parser.add_argument("--annex-evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    audit = {"implementation": implementation_identity(), "model_extractions": 0, "documents": [],
             "limitation": "Development regression, not held-out evaluation or all-cell accuracy review"}
    attempts = []
    connect = socket.socket.connect
    def reject(sock, address):
        attempts.append(str(address))
        raise RuntimeError("Cached regression is offline")
    socket.socket.connect = reject
    try:
        for label, filename, cache in [
            ("manual", "Borderline_Classification_Manual_v5_April_2026.pdf", args.manual_evidence),
            ("annex", "MDCG_2023-5.pdf", args.annex_evidence),
        ]:
            pdf = args.pdf_dir / filename
            before = sha256(pdf)
            pair, record = {}, {"name": filename, "sha256": before, "exports": {}}
            for fmt in ("json", "markdown"):
                run = args.output / f"{label}-{fmt}"
                ledger = convert_document(pdf, run, ExportOptions(fmt), evidence_dir=cache)
                package = run / ledger["artifact_location"]
                doc = _read_json(run / f'diagnostics/{ledger["document_key"]}/attempt-01/normalized.full.json')
                selected = select_content(doc, ExportOptions(fmt))
                path = package / ("document.UNVERIFIED.json" if fmt == "json" else "document.UNVERIFIED.md")
                if schema_errors(selected) or validate_export(selected, path) or sha256(pdf) != before or (run / "outputs").exists():
                    raise AssertionError(f"Broken contract: {label}/{fmt}")
                pair[fmt] = selected
                record["exports"][fmt] = {"status": ledger["status"], "pages": len(doc["pages"]), "assets": len(doc["assets"]),
                    "finding_counts": ledger["finding_counts"], "saved_export_checks": "passed", "source_preserved": True,
                    "elapsed_seconds_after_source_preflight": ledger["elapsed_seconds"],
                    "implementation_sha256": ledger["implementation"]["sha256"]}
            if pair["json"]["pages"] != pair["markdown"]["pages"] or pair["json"]["assets"] != pair["markdown"]["assets"]:
                raise AssertionError("Formats do not retain the same normalized content/assets")
            findings = pair["json"]["quality"]["findings"]
            if label == "manual":
                detected = any(f["code"] == "SOURCE_TEXT_LOSS" and f["page_number"] == 32 and "Rescue" in f["evidence"]["missing_tokens"] for f in findings)
            else:
                detected = all(any(f["code"] == "TABLE_COLUMN_CONTENT" and f["page_number"] == page for f in findings) for page in (8, 14))
            if not detected:
                raise AssertionError(f"Known material defect escaped the new checks: {label}")
            record["known_material_defect_detected"] = detected
            record["format_content_parity"] = True
            audit["documents"].append(record)
        audit["status"] = "passed"
    finally:
        socket.socket.connect = connect
        audit["connection_attempts"] = attempts
        atomic_json(args.output / "audit.json", audit)
    print(args.output / "audit.json")


if __name__ == "__main__":
    main()
