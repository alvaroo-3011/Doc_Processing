"""M1/M2 single-document API. Batch, recovery and resume are deliberately M3."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
import platform
import shutil
import time
import traceback

from . import __version__
from .config import ExportOptions, implementation_identity, profile_identity
from .exporters import select_content, validate_export, write_export
from .feasibility import walk
from .models import finding, schema_errors
from .normalize import identity, normalize, scale_bbox
from .source import capture_images, collect_source
from .storage import asset_name, atomic_bytes, atomic_json, sha256
from .validation import validate_document


def now():
    return datetime.now(timezone.utc).isoformat()


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _assets(raw, image_payloads, source_assets, package, source):
    result = []
    for page in raw.get("children") or []:
        import re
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


def _cached_evidence(probe, pdf, digest):
    """Explicit reuse only. Bind cache to source; record hashes of every read file."""
    manifest = _read_json(probe / "manifest.json")
    if manifest.get("status") != "needs_review" or manifest["source"]["sha256"] != digest:
        raise ValueError("Cached probe is incomplete or belongs to a different source")
    is_single = manifest.get("manifest_version") == "single-1"
    key = manifest.get("document_key") if is_single else None
    # Never trust a manifest's free-form artifact path as a filesystem command.
    if is_single and key != "document-" + digest[:16]:
        raise ValueError("Cached document key does not match the source")
    source_relative = f"review/{key}/source.pdf" if is_single else "review/source.pdf"
    attempt_relative = f"diagnostics/{key}/attempt-01" if is_single else "diagnostics/attempt-01"
    assets_relative = f"review/{key}/assets" if is_single else "review/assets"
    if manifest.get("source_hash_after") != digest or sha256(probe / source_relative) != digest:
        raise ValueError("Cached source identity is not intact")
    metadata = _read_json(probe / attempt_relative / "processing.json") if is_single else manifest
    from .marker_adapter import MARKER_CONFIG, MODEL_REPO, MODEL_REVISION
    if metadata.get("config") != MARKER_CONFIG or metadata.get("model", {}).get("repo") != MODEL_REPO or metadata.get("model", {}).get("revision") != MODEL_REVISION:
        raise ValueError("Cached extraction does not use the pinned text-layer/no-LLM profile")
    raw_relative = attempt_relative + "/marker.raw.json"
    raw_path = probe / raw_relative
    raw = _read_json(raw_path)
    payloads, read_files = {}, {"manifest.json": sha256(probe / "manifest.json"),
                               raw_relative: sha256(raw_path)}
    if is_single:
        read_files[attempt_relative + "/processing.json"] = sha256(probe / attempt_relative / "processing.json")
        # Unlike historical M0, single-1 inventories raw bytes. Reject a changed
        # cache instead of silently treating edited diagnostics as model evidence.
        if manifest.get("artifacts", {}).get(raw_relative) != sha256(raw_path):
            raise ValueError("Cached raw extraction checksum changed or missing from inventory")
        if manifest.get("artifacts", {}).get(attempt_relative + "/processing.json") != sha256(probe / attempt_relative / "processing.json"):
            raise ValueError("Cached processing identity checksum changed or missing from inventory")
    for page in raw.get("children") or []:
        for block in walk(page):
            for origin in block.get("images") or {}:
                name = asset_name(origin.replace("/", "_") + ".png")
                relative = assets_relative + "/" + name
                file = (probe / relative).resolve()
                if not file.is_relative_to(probe.resolve()):
                    raise ValueError("Cached image escapes evidence directory")
                if file.is_file():
                    payloads[name] = file.read_bytes()
                    read_files[relative] = sha256(file)
                    if is_single and manifest.get("artifacts", {}).get(relative) != sha256(file):
                        raise ValueError("Cached image checksum changed or missing from inventory")
    return raw, payloads, metadata, read_files


def convert_document(pdf: Path, destination: Path, options: ExportOptions = ExportOptions(), *,
                     model_dir: Path | None = None, evidence_dir: Path | None = None) -> dict:
    """Fresh one-document run, one recorded cycle; never retries implicitly.

    Both Python/Jupyter and the focused command below call this same API. Existing
    M0 evidence can be normalized without rerunning models, explicitly requested.
    """
    pdf, destination = Path(pdf).resolve(), Path(destination).resolve()
    if not pdf.is_file() or pdf.suffix.casefold() != ".pdf":
        raise ValueError(f"Expected a digital PDF file: {pdf}")
    if pdf.is_relative_to(destination) or destination == pdf.parent:
        raise ValueError("Output must not contain the source PDF")
    if destination.exists():
        raise FileExistsError("Use a fresh output directory; M3 resume is not implemented")
    if evidence_dir is None and model_dir is None:
        raise ValueError("Supply model_dir for extraction or evidence_dir for explicit cached-evidence reuse")
    if evidence_dir is not None and model_dir is not None:
        raise ValueError("Choose live extraction or cached evidence, not both")
    if evidence_dir is not None:
        evidence_dir = Path(evidence_dir).resolve()
        if destination.is_relative_to(evidence_dir) or evidence_dir.is_relative_to(destination):
            raise ValueError("Output and cached evidence directories must not overlap")
    digest = sha256(pdf)
    source = collect_source(pdf)
    if not source["pages"]:
        raise ValueError("PDF contains no pages")
    key = "document-" + digest[:16]
    destination.mkdir(parents=True, exist_ok=False)
    attempt = destination / "diagnostics" / key / "attempt-01"
    stage = destination / "_work" / key
    attempt.mkdir(parents=True)
    stage.mkdir(parents=True)
    identity_source = {"filename": pdf.name, "sha256": digest, "page_count": source["page_count"]}
    environment = {"python": platform.python_version(), "platform": platform.platform(),
        "packages": {d.metadata["Name"]: d.version for d in importlib.metadata.distributions()}}
    ledger = {"manifest_version": "single-1", "app_version": __version__, "implementation": implementation_identity(), "source": identity_source,
              "document_key": key, "profile": profile_identity(), "options": vars(options), "status": "processing",
              "attempts": [{"number": 1, "status": "processing", "started_at": now()}],
              "started_at": now(), "artifacts": {}, "limitations": ["Single-document cycle only; no batch/recovery/resume", "Uncalibrated preservation profile; all usable exports need review"]}
    atomic_json(destination / "manifest.json", ledger)
    started = time.perf_counter()
    try:
        atomic_json(attempt / "source-evidence.json", source)
        atomic_json(attempt / "environment.json", environment)
        atomic_json(attempt / "profile.json", profile_identity())
        if not any(p["text"].strip() for p in source["pages"]):
            ledger["status"] = "unsupported"
            ledger["reason"] = "Scanned-only/no selectable text; OCR is outside scope. No model work performed."
            review = destination / "review" / key
            review.mkdir(parents=True)
            shutil.copyfile(pdf, review / "source.pdf")
            atomic_json(review / "issues.json", {"status": "unsupported", "reason": ledger["reason"]})
            ledger["artifact_location"] = "review/" + key
        else:
            source_assets, capture_errors = capture_images(pdf, source, stage)
            if evidence_dir is not None:
                raw, payloads, metadata, read_files = _cached_evidence(Path(evidence_dir).resolve(), pdf, digest)
                metadata = {**metadata, "evidence_origin": "cached extraction; source evidence freshly collected"}
                atomic_json(attempt / "cache-inputs.json", {"files": read_files, "limitation": "Hashes record reused bytes, not authenticity or source accuracy"})
            else:
                from .marker_adapter import MARKER_CONFIG, extract, verify_model
                metadata = {"config": MARKER_CONFIG, "model": verify_model(Path(model_dir).resolve()), "evidence_origin": "live extraction"}
                extracted = extract(pdf, Path(model_dir).resolve())
                raw, payloads = extracted.raw, extracted.images
            atomic_json(attempt / "marker.raw.json", raw)
            atomic_json(attempt / "processing.json", metadata)
            assets = _assets(raw, payloads, source_assets, stage, source)
            document = normalize(raw, source, identity_source, metadata, assets)
            document["processing"]["environment_reference"] = f"../../diagnostics/{key}/attempt-01/environment.json"
            for error in capture_errors:
                document["quality"]["findings"].append(finding("SOURCE_IMAGE_CAPTURE_FAILED", "Independent image region could not be rendered.", stage="assets", page=error["page_number"], evidence=error))
            validation = validate_document(document, source, stage)
            document["quality"]["findings"] = validation["findings"]
            atomic_json(attempt / "normalized.full.json", document)
            selected = select_content(document, options)
            if schema_errors(selected):
                raise ValueError("Normalized/selected document does not conform to document-v1; see diagnostics")
            extension = "json" if options.format == "json" else "md"
            filename = f"document.UNVERIFIED.{extension}"
            write_export(selected, stage / filename)
            export_issues = validate_export(selected, stage / filename)
            if export_issues:
                selected["quality"]["findings"].extend(export_issues)
                write_export(selected, stage / filename)
            # Save all checks, including the final bytes, rather than declaring
            # success because writing the export did not raise an exception.
            validation["findings"] = selected["quality"]["findings"]
            validation["export_findings"] = validate_export(selected, stage / filename)
            if validation["export_findings"]:
                raise ValueError("Export fidelity failed; unsafe draft retained only in _work and diagnostics")
            if selected["processing"]["implementation_sha256"] != ledger["implementation"]["sha256"]:
                raise RuntimeError("Core files changed during conversion; refusing an inconsistent implementation identity")
            atomic_json(stage / "validation.json", validation)
            atomic_json(stage / "issues.json", {"status": "needs_review", "findings": selected["quality"]["findings"]})
            shutil.copyfile(pdf, stage / "source.pdf")
            if sha256(pdf) != digest or sha256(stage / "source.pdf") != digest:
                raise ValueError("Source hash changed during conversion")
            review = destination / "review" / key
            review.parent.mkdir(parents=True, exist_ok=True)
            stage.rename(review)
            ledger["status"] = "needs_review"
            ledger["artifact_location"] = "review/" + key
            ledger["finding_counts"] = dict(Counter(f["code"] for f in selected["quality"]["findings"]))
            ledger["checks"] = {"schema": True, "saved_export": True, "source_preserved": True,
                                "automatic_verification_is_not_accuracy": True}
    except BaseException as error:
        ledger["status"] = "interrupted" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "failed"
        ledger["error"] = {"type": type(error).__name__, "message": str(error)}
        atomic_bytes(attempt / "error.txt", traceback.format_exc().encode("utf-8"))
        review = destination / "review" / key
        review.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pdf, review / "source.pdf")
        atomic_json(review / "issues.json", {"status": ledger["status"], "error": ledger["error"]})
        ledger["artifact_location"] = "review/" + key
        raise
    finally:
        ledger["source_hash_after"] = sha256(pdf)
        ledger["elapsed_seconds"] = round(time.perf_counter() - started, 3)
        ledger["finished_at"] = now()
        ledger["attempts"][0].update(status=ledger["status"], finished_at=ledger["finished_at"])
        for file in destination.rglob("*"):
            if file.is_file() and file.name != "manifest.json" and "_work" not in file.relative_to(destination).parts:
                ledger["artifacts"][file.relative_to(destination).as_posix()] = sha256(file)
        atomic_json(destination / "manifest.json", ledger)
    return ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--format", choices=("json", "markdown"), required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--model-dir", type=Path)
    source.add_argument("--evidence-dir", type=Path, help="Existing M0/single result, bound to source hash; no model rerun")
    parser.add_argument("--exclude-footnotes", action="store_true")
    parser.add_argument("--exclude-references", action="store_true")
    args = parser.parse_args()
    result = convert_document(args.pdf, args.output,
        ExportOptions(args.format, not args.exclude_footnotes, not args.exclude_references),
        model_dir=args.model_dir, evidence_dir=args.evidence_dir)
    print(json.dumps({k: result[k] for k in ("status", "artifact_location", "elapsed_seconds")}, indent=2))


if __name__ == "__main__":
    main()
