"""Single-PDF notebook boundary: durable run-once guard, summary and portable ZIP.

No Google, model or kernel imports. The Colab notebook invokes this module with
its private interpreter; extraction/validation remain in single.convert_document.
This is not batch recovery or resume.
"""

import argparse
from html import escape
import json
import os
from pathlib import Path
import tempfile
import traceback
import uuid
import zipfile

from . import __version__
from .config import ExportOptions, implementation_identity, profile_identity
from .storage import atomic_bytes, atomic_json, sha256


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _summary(session, operation):
    result = session / "result"
    manifest_path = result / "manifest.json"
    manifest = _read(manifest_path) if manifest_path.is_file() else {}
    summary = {
        "status": operation["status"], "source": operation["request"]["source"],
        "options": operation["request"]["options"], "reused_saved_result": False,
        "elapsed_seconds": manifest.get("elapsed_seconds"),
        "artifact_location": manifest.get("artifact_location"),
        "checks": manifest.get("checks", {}), "finding_counts": manifest.get("finding_counts", {}),
        "error": operation.get("error", manifest.get("error")),
        "limitation": "Experimental automatic checks, not human verification. No batch, recovery or resume.",
    }
    location = summary["artifact_location"]
    issues_path = (result / location / "issues.json").resolve() if location else None
    if issues_path and not issues_path.is_relative_to(result):
        raise ValueError("Artifact location escapes the result directory")
    if issues_path and issues_path.is_file():
        findings = _read(issues_path).get("findings", [])
        summary["flagged_pdf_pages"] = sorted({f["page_number"] for f in findings if f["severity"] == "blocking" and f["page_number"]})
    else:
        summary["flagged_pdf_pages"] = []
    lines = ["# Single-PDF conversion report", "", f'Status: **{summary["status"]}**', "",
             "UNVERIFIED: review the draft before using it. Automatic checks do not guarantee transcription accuracy.", "",
             "Source: " + escape(json.dumps(summary["source"]["filename"], ensure_ascii=False)),
             "SHA-256: " + summary["source"]["sha256"],
             "Settings: " + json.dumps(summary["options"], sort_keys=True), ""]
    if location:
        lines.extend([f"Artifacts: `{location}/`", ""])
    if summary["error"]:
        lines.extend(["Processing error (details in diagnostics):", "", "```json", json.dumps(summary["error"], ensure_ascii=False, indent=2), "```", ""])
    if manifest.get("reason"):
        summary["reason"] = manifest["reason"]
        lines.extend(["Reason: " + manifest["reason"], ""])
    if summary["flagged_pdf_pages"]:
        lines.extend(["Flagged PDF pages: " + ", ".join(map(str, summary["flagged_pdf_pages"])), ""])
    lines.extend(["## Check findings", ""])
    for code, count in sorted(summary["finding_counts"].items()):
        lines.append(f"- {code}: {count}")
    lines.extend(["", "Full source/region/table evidence is in diagnostics; readable drafts and original source copies are under review.", ""])
    atomic_json(result / "report.json", summary)
    atomic_bytes(result / "report.md", "\n".join(lines).encode("utf-8"))
    return summary


def run_once(session: Path, pdf: Path, options: ExportOptions, *, model_dir=None, evidence_dir=None):
    """Run one explicit cycle, or inspect its saved outcome without retrying.

    The request is durable before source preflight/model imports. Even a failure
    before single.py can create a manifest cannot trigger an accidental retry.
    A changed source/configuration/core requires a new session, never overwrite.
    """
    session, pdf = Path(session).resolve(), Path(pdf).resolve()
    if not pdf.is_file() or not pdf.is_relative_to(session / "inputs"):
        raise ValueError("Upload one PDF into this session's inputs folder first")
    if (model_dir is None) == (evidence_dir is None):
        raise ValueError("Choose model_dir or explicit cached evidence, not both")
    request = {"app_version": __version__, "implementation_sha256": implementation_identity()["sha256"],
        "profile": profile_identity(), "source": {"filename": pdf.name, "sha256": sha256(pdf)}, "options": vars(options),
        "extraction": "cached" if evidence_dir else "live"}
    operation_path, result = session / "operation.json", session / "result"
    if operation_path.exists():
        saved = _read(operation_path)
        if saved["request"] != request:
            raise RuntimeError("Saved run has a different PDF, format, exclusions or core. Download it and start setup again; nothing was overwritten.")
        if saved["status"] == "processing":
            # An interrupted kernel may not have flushed the child process. Do
            # not alter the ledger or start another worker while it might run.
            return {"status": "processing_or_interrupted", "reused_saved_result": True,
                    "message": "No new attempt started. Download available diagnostics; this is not a completed outcome."}
        manifest = result / "manifest.json"
        if manifest.is_file():
            recorded = _read(manifest)
            if recorded.get("source", {}).get("sha256") != request["source"]["sha256"] or recorded.get("options") != vars(options):
                raise RuntimeError("Saved manifest does not match the request; nothing was overwritten")
            for relative, digest in recorded.get("artifacts", {}).items():
                target = (result / relative).resolve()
                if not target.is_relative_to(result) or not target.is_file() or sha256(target) != digest:
                    raise RuntimeError("A saved conversion artifact is missing or changed. Download diagnostics; no retry started.")
        summary = _summary(session, saved)
        summary["reused_saved_result"] = True
        return summary
    if result.exists():
        raise RuntimeError("Result directory exists without a notebook operation record; nothing was overwritten")
    operation = {"operation_version": "colab-single-1", "request": request, "status": "processing"}
    atomic_json(operation_path, operation)
    try:
        from .single import convert_document
        manifest = convert_document(pdf, result, options, model_dir=model_dir, evidence_dir=evidence_dir)
        operation["status"] = manifest["status"]
    except BaseException as error:
        operation["status"] = "interrupted" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "failed"
        operation["error"] = {"type": type(error).__name__, "message": str(error)}
        atomic_bytes(result / "diagnostics/notebook/error.txt", traceback.format_exc().encode("utf-8"))
        # Preflight failures can occur before the core creates review/source.
        if not (result / "manifest.json").exists():
            atomic_bytes(result / "review/input-source.pdf", pdf.read_bytes())
        raise
    finally:
        atomic_json(operation_path, operation)
        _summary(session, operation)
    return _summary(session, operation)


def create_download(session: Path, runtime_check: Path | None = None, setup_error: Path | None = None) -> Path:
    """Allowlisted deliverables only. Refuse symlink traversal; fresh ZIP per call."""
    session = Path(session).resolve()
    result = session / "result"
    if result.is_symlink():
        raise ValueError("Result directory is a symlink")
    entries = {}
    if result.exists():
        for name in ("manifest.json", "report.json", "report.md", "outputs", "review", "diagnostics"):
            root = result / name
            paths = [root] if root.is_file() else (root.rglob("*") if root.is_dir() else [])
            for path in paths:
                # Ancestor symlinks matter too: rglob may have traversed one.
                relative = path.relative_to(result)
                if path.is_symlink() or any((result / Path(*relative.parts[:i])).is_symlink() for i in range(1, len(relative.parts))):
                    raise ValueError("A deliverable path is a symlink; no archive was created")
                if path.is_file():
                    if not path.resolve().is_relative_to(result):
                        raise ValueError("A deliverable escapes the result directory")
                    entries[relative.as_posix()] = path
    for path, arcname in [(session / "operation.json", "diagnostics/colab-operation.json"),
                           (runtime_check, "diagnostics/runtime-check.json"), (setup_error, "diagnostics/setup-error.json")]:
        if path is not None and Path(path).is_file():
            path = Path(path)
            if path.is_symlink():
                raise ValueError("Diagnostic path is a symlink")
            if arcname in entries:
                raise ValueError("Diagnostic archive name collision")
            entries[arcname] = path
    if not entries:
        raise ValueError("No results or setup diagnostics are available")
    output = session / "downloads"
    output.mkdir(exist_ok=True)
    target = output / f"pdf-converter-results-{uuid.uuid4().hex[:12]}.zip"
    fd, temporary = tempfile.mkstemp(prefix=".zip-pending-", dir=output)
    os.close(fd)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, path in sorted(entries.items()):
                archive.write(path, arcname=name)
            index = {"archive_version": "single-1", "files": {name: sha256(path) for name, path in sorted(entries.items())},
                     "limitation": "Diagnostics may contain private source content. Do not publish this archive automatically."}
            archive.writestr("archive-index.json", json.dumps(index, indent=2))
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip() is not None:
                raise ValueError("ZIP CRC check failed")
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--session", type=Path, required=True)
    run.add_argument("--pdf", type=Path, required=True)
    run.add_argument("--format", choices=("markdown", "json"), required=True)
    extraction = run.add_mutually_exclusive_group(required=True)
    extraction.add_argument("--model-dir", type=Path)
    extraction.add_argument("--evidence-dir", type=Path)
    run.add_argument("--exclude-footnotes", action="store_true")
    run.add_argument("--exclude-references", action="store_true")
    download = commands.add_parser("download")
    download.add_argument("--session", type=Path, required=True)
    download.add_argument("--runtime-check", type=Path)
    download.add_argument("--setup-error", type=Path)
    download.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        result = run_once(args.session, args.pdf, ExportOptions(args.format, not args.exclude_footnotes, not args.exclude_references),
                          model_dir=args.model_dir, evidence_dir=args.evidence_dir)
        print(json.dumps(result, ensure_ascii=True, indent=2))
    else:
        archive = create_download(args.session, args.runtime_check, args.setup_error)
        atomic_json(args.receipt, {"path": str(archive), "sha256": sha256(archive)})
        print(archive)


if __name__ == "__main__":
    main()
