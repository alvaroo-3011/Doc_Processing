"""Local end-to-end notebook-cell/worker/ZIP check using real cached PDF evidence.

Colab upload/download and setup/model availability are simulated. Conversion and
download cells call the actual isolated worker; only the extraction input switches
to cached evidence to avoid repeating successful model work. Not a live Colab test.
"""

import argparse
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
from types import SimpleNamespace
import zipfile

from pdf_converter.config import ExportOptions, implementation_identity
from pdf_converter.exporters import select_content, validate_export
from pdf_converter.storage import atomic_json, sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    args.output.mkdir(parents=True, exist_ok=False)
    notebook = json.loads((root / "notebooks/convert_single_pdf_colab.ipynb").read_text(encoding="utf-8"))
    cells = {c["id"]: "".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"}
    original_hash = sha256(args.pdf)
    audit = {"workflow": "local-notebook-cells", "actual_colab": False, "models_loaded": False,
             "setup": "simulated ready", "upload_download": "simulated Colab files API", "cases": [],
             "implementation": implementation_identity()}
    for label, fmt, footnotes, references in [("markdown-default", "markdown", True, True), ("json-exclusions", "json", False, False)]:
        case = args.output.resolve() / label
        session = case / "session"
        session.mkdir(parents=True)
        health = case / "runtime-check.json"
        atomic_json(health, {"status": "passed", "evidence": "simulated for cell-flow check, not an actual preflight"})
        downloads, commands = [], []

        def check_call(command):
            actual = list(command)
            if actual[4:5] == ["run"] and "pdf_converter.colab" in actual:
                index = actual.index("--model-dir")
                actual[index:index + 2] = ["--evidence-dir", str(args.evidence_dir.resolve())]
            commands.append({"notebook": command, "executed": actual})
            completed = subprocess.run(actual, check=True, capture_output=True, text=True)
            print(completed.stdout, end="")

        ns = {"Path": Path, "json": json, "subprocess": SimpleNamespace(check_call=check_call),
              "files": SimpleNamespace(upload=lambda: {args.pdf.name: args.pdf.read_bytes()}, download=lambda path: downloads.append(Path(path))),
              "bundle": case, "session": session, "health_path": health,
              "setup_error_path": case / "setup-error.json", "worker_python": Path(sys.executable),
              "package_ready": True, "model_ready": True, "model_dir": session / "models"}
        exec(compile(cells["single-upload"], "single-upload", "exec"), ns)
        options = cells["single-options"].replace("output_format = 'markdown'", f"output_format = {fmt!r}")
        options = options.replace("include_footnotes = True", f"include_footnotes = {footnotes}")
        options = options.replace("include_references = True", f"include_references = {references}")
        exec(compile(options, "single-options", "exec"), ns)
        exec(compile(cells["single-convert"], "single-convert", "exec"), ns)
        manifest_path = session / "result/manifest.json"
        before = manifest_path.read_bytes()
        operation_before = (session / "operation.json").read_bytes()
        exec(compile(cells["single-convert"], "single-convert-repeated", "exec"), ns)
        if manifest_path.read_bytes() != before or (session / "operation.json").read_bytes() != operation_before:
            raise AssertionError("Repeating a conversion altered its attempt ledger")
        # These must never appear in the downloadable archive.
        for relative in ("models/private-weights.pth", "worker/private.env", "result/_work/partial.txt"):
            path = session / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("excluded test sentinel", encoding="utf-8")
        exec(compile(cells["single-download"], "single-download", "exec"), ns)
        archive = downloads[0]
        extracted = case / "unzipped"
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None:
                raise AssertionError("ZIP CRC failure")
            for name in z.namelist():
                p = PurePosixPath(name)
                if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name:
                    raise AssertionError("Unsafe ZIP entry")
                if any(part in name for part in ("private-weights", "private.env", "_work/", "inputs/")):
                    raise AssertionError("Private workspace included in archive")
            index = json.loads(z.read("archive-index.json"))
            import hashlib
            for name, digest in index["files"].items():
                if hashlib.sha256(z.read(name)).hexdigest() != digest:
                    raise AssertionError("Archive index mismatch")
            z.extractall(extracted)
        manifest = json.loads((extracted / "manifest.json").read_text(encoding="utf-8"))
        location = extracted / manifest["artifact_location"]
        full = json.loads((extracted / f'diagnostics/{manifest["document_key"]}/attempt-01/normalized.full.json').read_text(encoding="utf-8"))
        selected = select_content(full, ExportOptions(fmt, footnotes, references))
        export = location / ("document.UNVERIFIED.md" if fmt == "markdown" else "document.UNVERIFIED.json")
        if validate_export(selected, export) or sha256(location / "source.pdf") != original_hash or len(manifest["attempts"]) != 1:
            raise AssertionError("Downloaded export/source/attempt contract failed")
        if sha256(args.pdf) != original_hash or sha256(ns["pdf_path"]) != original_hash:
            raise AssertionError("Source or uploaded bytes changed")
        if manifest["status"] != "needs_review" or (extracted / "outputs").exists():
            raise AssertionError("Uncertain content escaped review routing")
        audit["cases"].append({"case": label, "status": manifest["status"], "pages": manifest["source"]["page_count"],
            "assets": len(selected["assets"]), "excluded_blocks": len(selected["export"]["excluded_blocks"]),
            "one_attempt_after_repeated_cell": True, "downloaded_export_checks": "passed", "source_preserved": True,
            "archive_sha256": sha256(archive), "commands": commands})
    audit["status"] = "passed"
    atomic_json(args.output / "audit.json", audit)
    print(args.output / "audit.json")


if __name__ == "__main__":
    main()
