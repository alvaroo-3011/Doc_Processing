"""One attempt's extraction -> normalization -> validation -> staged export.

Shared by single.py (M1/M2) and batch.py (M3). Orchestration, ledgers, routing
and retries stay with the callers; this module never promotes or retries.
"""

import json
from pathlib import Path
import re

from .config import ExportOptions, profile_identity
from .exporters import select_content, validate_export, write_export
from .feasibility import walk
from .models import finding, schema_errors
from .normalize import identity, normalize, scale_bbox
from .source import capture_images
from .storage import asset_name, atomic_bytes, atomic_json, sha256
from .validation import validate_document


class ExportFidelityError(ValueError):
    """The saved export bytes failed their own checks; the draft is unsafe."""


def build_assets(raw, image_payloads, source_assets, package, source):
    result = []
    for page in raw.get("children") or []:
        match = re.fullmatch(r"/page/(\d+)(?:/Page/\d+)?", str(page.get("id", "")))
        if not match:
            raise ValueError("Unknown page identity in image evidence")
        number = int(match[1]) + 1
        original = next(p for p in source["pages"] if p["page_number"] == number)
        for block in walk(page):
            for origin in block.get("images") or {}:
                name = asset_name(origin.replace("/", "_") + ".png")
                if name not in image_payloads:
                    continue  # normalization records the missing payload as blocking
                atomic_bytes(package / "assets" / name, image_payloads[name])
                result.append({"id": identity("a-", origin), "path": "assets/" + name,
                    "media_type": "image/png", "sha256": sha256(package / "assets" / name),
                    "source_span": {"page_number": number, "bbox": scale_bbox(block.get("bbox"), page["bbox"], original["width"], original["height"])},
                    "caption_block_ids": [], "method": "marker-render", "origin_id": origin})
    for asset in source_assets:
        result.append({"id": identity("a-", asset["path"]), "path": asset["path"], "media_type": "image/png",
            "sha256": asset["sha256"], "source_span": {"page_number": asset["page_number"], "bbox": asset["bbox"]},
            "caption_block_ids": [], "method": "source-page-region-render"})
    return result


def save_raw_evidence(attempt_dir: Path, raw: dict, payloads: dict, metadata: dict, *, keep_payloads: bool) -> None:
    atomic_json(attempt_dir / "marker.raw.json", raw)
    atomic_json(attempt_dir / "processing.json", metadata)
    if keep_payloads:
        # Batch recovery can re-normalize from these bytes without rerunning models.
        for name, data in payloads.items():
            atomic_bytes(attempt_dir / "marker-images" / asset_name(name), data)
        atomic_json(attempt_dir / "marker-images.json",
                    {name: sha256(attempt_dir / "marker-images" / name) for name in sorted(payloads)})


def load_raw_evidence(attempt_dir: Path):
    """Reload one earlier attempt's saved raw extraction, checking every byte read."""
    raw = json.loads((attempt_dir / "marker.raw.json").read_text(encoding="utf-8"))
    metadata = json.loads((attempt_dir / "processing.json").read_text(encoding="utf-8"))
    inventory = json.loads((attempt_dir / "marker-images.json").read_text(encoding="utf-8"))
    payloads = {}
    for name, digest in inventory.items():
        path = attempt_dir / "marker-images" / asset_name(name)
        if sha256(path) != digest:
            raise ValueError(f"Saved extraction image changed: {name}")
        payloads[name] = path.read_bytes()
    return raw, payloads, metadata


def decide_status(findings: list[dict], profile: dict | None = None) -> str:
    """`validated` needs a calibrated profile and zero blocking findings.

    The current profile is uncalibrated, so every usable draft is needs_review.
    Callers must still route by this decision rather than assume either value.
    """
    profile = profile or profile_identity()
    if not profile.get("calibrated"):
        return "needs_review"
    return "needs_review" if any(f["severity"] == "blocking" for f in findings) else "validated"


def build_package(pdf: Path, source: dict, identity_source: dict, options: ExportOptions, *,
                  stage: Path, attempt_dir: Path, extraction, environment_reference: str,
                  keep_payloads: bool = False, profile: dict | None = None, capture=capture_images) -> dict:
    """Run one attempt into `stage`. `extraction()` returns (raw, payloads, metadata).

    Raw evidence is saved before normalization so a later attempt can reuse it.
    Returns status/selected/validation; raises on unsafe output.
    """
    source_assets, capture_errors = capture(pdf, source, stage)
    raw, payloads, metadata = extraction()
    save_raw_evidence(attempt_dir, raw, payloads, metadata, keep_payloads=keep_payloads)
    assets = build_assets(raw, payloads, source_assets, stage, source)
    document = normalize(raw, source, identity_source, metadata, assets)
    document["processing"]["environment_reference"] = environment_reference
    for error in capture_errors:
        document["quality"]["findings"].append(finding("SOURCE_IMAGE_CAPTURE_FAILED", "Independent image region could not be rendered.", stage="assets", page=error["page_number"], evidence=error))
    validation = validate_document(document, source, stage)
    document["quality"]["findings"] = validation["findings"]
    atomic_json(attempt_dir / "normalized.full.json", document)
    selected = select_content(document, options)
    if schema_errors(selected):
        raise ValueError("Normalized/selected document does not conform to document-v1; see diagnostics")
    status = decide_status(selected["quality"]["findings"], profile)
    selected["quality"]["status"] = status
    extension = "json" if options.format == "json" else "md"
    filename = f"document.{extension}" if status == "validated" else f"document.UNVERIFIED.{extension}"
    write_export(selected, stage / filename)
    export_issues = validate_export(selected, stage / filename)
    if export_issues:
        selected["quality"]["findings"].extend(export_issues)
        if status == "validated":
            # A file that failed its own export checks can never stay validated.
            (stage / filename).unlink()
            status = selected["quality"]["status"] = "needs_review"
            filename = f"document.UNVERIFIED.{extension}"
        write_export(selected, stage / filename)
    # Save all checks, including the final bytes, rather than declaring
    # success because writing the export did not raise an exception.
    validation["status"] = status
    validation["findings"] = selected["quality"]["findings"]
    validation["export_findings"] = validate_export(selected, stage / filename)
    if validation["export_findings"]:
        raise ExportFidelityError("Export fidelity failed; unsafe draft retained only in _work and diagnostics")
    atomic_json(stage / "validation.json", validation)
    return {"status": status, "selected": selected, "validation": validation, "export": filename}
