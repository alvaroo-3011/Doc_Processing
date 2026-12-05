"""Local end-to-end batch-notebook check with real PDFs and cached evidence.

Runs the real upload/options/convert/download cells with the actual isolated
worker (`python -I -m pdf_converter`, i.e. the installed wheel). Only Colab's
files API and setup readiness are simulated, and extraction switches to cached
evidence so models are not rerun. This is not a live Colab test.
"""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
from types import SimpleNamespace
import zipfile

from pdf_converter.reporting import broken_links
from pdf_converter.storage import atomic_json, sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdfs", type=Path, nargs="+")
    parser.add_argument("--evidence-dir", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    args.output.mkdir(parents=True, exist_ok=False)
    notebook = json.loads((root / "notebooks/convert_pdfs_colab.ipynb").read_text(encoding="utf-8"))
    cells = {c["id"]: "".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"}
    originals = {p.name: sha256(p) for p in args.pdfs}
    case = args.output.resolve()
    session = case / "session"
    session.mkdir()
    health = case / "runtime-check.json"
    atomic_json(health, {"status": "passed", "evidence": "simulated for cell-flow check, not an actual preflight"})
    downloads, commands = [], []

    def swap(command):
        actual = list(command)
        if "--model-dir" in actual and actual[3] == "pdf_converter":
            index = actual.index("--model-dir")
            actual[index:index + 2] = [x for d in args.evidence_dir for x in ("--evidence-dir", str(d.resolve()))]
        commands.append({"notebook": [str(x) for x in command], "executed": [str(x) for x in actual]})
        return actual

    ns = {"Path": Path, "json": json,
          "subprocess": SimpleNamespace(Popen=lambda c, **kw: subprocess.Popen(swap(c), **kw), DEVNULL=subprocess.DEVNULL,
                                        check_call=lambda c: subprocess.check_call(swap(c))),
          "files": SimpleNamespace(upload=lambda: {p.name: p.read_bytes() for p in args.pdfs}, download=lambda p: downloads.append(Path(p))),
          "bundle": case, "session": session, "health_path": health, "setup_error_path": case / "setup-error.json",
          "worker_python": Path(sys.executable), "package_ready": True, "model_ready": True, "model_dir": session / "models"}
    for cid in ("batch-upload", "batch-options", "batch-convert"):
        exec(compile(cells[cid], cid, "exec"), ns)
    run_dir = ns["run_dir"]
    first = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    exec(compile(cells["batch-convert"], "batch-convert-repeated", "exec"), ns)
    second = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    if {k: d["attempts"] for k, d in first["documents"].items()} != {k: d["attempts"] for k, d in second["documents"].items()}:
        raise AssertionError("Repeating the convert cell changed attempt records")
    for relative in ("models/private-weights.pth", "worker/private.env"):
        path = session / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("excluded test sentinel", encoding="utf-8")
    (run_dir / "_work" / "partial.txt").parent.mkdir(exist_ok=True)
    (run_dir / "_work" / "partial.txt").write_text("excluded", encoding="utf-8")
    exec(compile(cells["batch-download"], "batch-download", "exec"), ns)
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
        prefix = run_dir.name + "/"
        index = json.loads(z.read(prefix + "archive-index.json"))
        for name, digest in index["files"].items():
            if hashlib.sha256(z.read(prefix + name)).hexdigest() != digest:
                raise AssertionError("Archive index mismatch")
        contents = {n[len(prefix):]: z.read(n) for n in z.namelist() if n.startswith(prefix)}
        if broken_links(contents):
            raise AssertionError("Broken links in archive")
        z.extractall(extracted)
    root_dir = extracted / run_dir.name
    manifest = json.loads((root_dir / "manifest.json").read_text(encoding="utf-8"))
    report = json.loads((root_dir / "report.json").read_text(encoding="utf-8"))
    if sorted(d["filename"] for d in report["documents"]) != sorted(originals):
        raise AssertionError("Report does not reconcile every input")
    for doc in manifest["documents"].values():
        location = root_dir / doc["artifact_location"]
        if doc["status"] == "needs_review":
            if location.parent.name != "review" or not list(location.glob("document.UNVERIFIED.*")):
                raise AssertionError("Review routing failed")
            if sha256(location / "source.pdf") != originals[doc["filename"]]:
                raise AssertionError("Review source copy differs")
        if len(doc["attempts"]) > 3:
            raise AssertionError("Attempt limit exceeded")
    if (root_dir / "outputs").exists():
        raise AssertionError("Uncertain content escaped review routing")
    if {p.name: sha256(p) for p in args.pdfs} != originals:
        raise AssertionError("Source PDFs changed")
    if (root_dir / "diagnostics" / "runtime-check.json").read_bytes() != health.read_bytes():
        raise AssertionError("Setup diagnostics missing from archive")
    audit = {"workflow": "local-batch-notebook-cells", "actual_colab": False, "models_loaded": False,
             "setup": "simulated ready", "upload_download": "simulated Colab files API", "status": "passed",
             "counts": report["counts"], "documents": [{k: d[k] for k in ("filename", "status", "page_count")} | {"attempts": len(d["attempts"])} for d in report["documents"]],
             "repeat_convert_cell_kept_attempts": True, "archive": str(archive), "archive_sha256": sha256(archive),
             "archive_entries": len(contents), "commands": commands}
    atomic_json(args.output / "audit.json", audit)
    print(json.dumps({k: audit[k] for k in ("status", "counts", "documents")}, indent=2))


if __name__ == "__main__":
    main()
