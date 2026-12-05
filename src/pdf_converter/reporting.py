"""Reports recomputed from the batch manifest, plus the portable results ZIP."""

from collections import Counter
from html import escape
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
import uuid
import zipfile

from .storage import atomic_bytes, atomic_json, sha256

ARCHIVE_ROOTS = ("manifest.json", "report.md", "report.json", "outputs", "review", "diagnostics")
_LINK = re.compile(r"""(?:\]\(|src=["'])(assets/[^)"'\s]+)""")


def _md(text) -> str:
    """Neutralize Markdown/HTML control characters in untrusted names."""
    return escape(str(text)).replace("|", "\\|").replace("`", "\\`").replace("[", "\\[").replace("]", "\\]")


def summarize(manifest: dict) -> dict:
    documents = list(manifest["documents"].values())
    counts = Counter(d["status"] for d in documents)
    return {
        "report_version": "batch-1", "run_id": manifest["run_id"], "run_status": manifest["status"],
        "counts": {s: counts.get(s, 0) for s in ("validated", "needs_review", "failed", "unsupported")},
        "incomplete": sum(v for s, v in counts.items() if s not in ("validated", "needs_review", "failed", "unsupported")),
        "options": manifest["options"], "profile": manifest["profile"]["id"],
        "profile_calibrated": manifest["profile"]["calibrated"],
        "run_error": manifest.get("run_error"),
        "documents": [{
            "key": d["key"], "filename": d["filename"], "sha256": d["sha256"], "page_count": d.get("page_count"),
            "status": d["status"], "artifact_location": d.get("artifact_location"),
            "flagged_pages": d.get("flagged_pages", []), "finding_counts": d.get("finding_counts", {}),
            "stop_reason": d.get("stop_reason"),
            "source_unchanged": manifest.get("source_hashes_after", {}).get(d["key"]) == d["sha256"],
            "attempts": [{k: a.get(k) for k in ("number", "pass", "strategy", "status", "category", "elapsed_seconds", "error")}
                         for a in d["attempts"]],
        } for d in documents],
        "limitations": manifest.get("limitations", []),
    }


def write_reports(run_dir: Path) -> dict:
    run_dir = Path(run_dir)
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    summary = summarize(manifest)
    c = summary["counts"]
    lines = ["# PDF conversion report", "",
             f"Run `{manifest['run_id']}` — status **{manifest['status']}**", "",
             f"{len(summary['documents'])} PDFs: {c['validated']} validated, {c['needs_review']} needs review, "
             f"{c['failed']} failed, {c['unsupported']} unsupported"
             + (f", {summary['incomplete']} incomplete." if summary["incomplete"] else "."), "",
             "Validated means the automatic checks passed; it is not a manual accuracy guarantee.",
             "Drafts under `review/` are UNVERIFIED: check flagged PDF pages (especially tables) before use.", ""]
    if not summary["profile_calibrated"]:
        lines += [f"Validation profile `{summary['profile']}` is uncalibrated, so no draft can be validated yet.", ""]
    if summary["run_error"]:
        lines += ["**Run stopped:** " + _md(summary["run_error"]["message"]), "",
                  "Fix the problem above, then resume this run (`--resume <run folder>`).", ""]
    if manifest["status"] == "interrupted":
        lines += ["**Interrupted:** unfinished documents have no completed outcome. Resume to continue.", ""]
    o = manifest["options"]
    lines += [f"Settings: format {o['format']}; footnotes {'included' if o['include_footnotes'] else 'excluded'}; "
              f"references {'included' if o['include_references'] else 'excluded'}.", "",
              "| # | PDF | Pages | Status | Attempts | Location |", "| --- | --- | --- | --- | --- | --- |"]
    for index, d in enumerate(summary["documents"], 1):
        location = f"`{d['artifact_location']}/`" if d["artifact_location"] else "—"
        lines.append(f"| {index} | {_md(d['filename'])} | {d['page_count'] or '—'} | {d['status']} | {len(d['attempts'])} | {location} |")
    actions = [d for d in summary["documents"] if d["status"] != "validated"]
    if actions:
        lines += ["", "## Review actions", ""]
        for d in actions:
            pages = ", ".join(map(str, d["flagged_pages"][:20])) + (" …" if len(d["flagged_pages"]) > 20 else "")
            lines.append(f"- **{_md(d['filename'])}** ({d['status']})" + (f" — PDF pages {pages}" if pages else ""))
            if d["stop_reason"]:
                lines.append(f"  - {_md(d['stop_reason'])}")
            for a in d["attempts"]:
                detail = f": {_md(a['error']['message'])}" if a.get("error") else ""
                lines.append(f"  - attempt {a['number']} ({a['strategy']}) → {a['status']}{' / ' + a['category'] if a['category'] else ''}{detail}")
            if d["finding_counts"]:
                top = sorted(d["finding_counts"].items(), key=lambda kv: (-kv[1], kv[0]))[:6]
                lines.append("  - findings: " + ", ".join(f"{_md(k)} ×{v}" for k, v in top))
    changed = [d["filename"] for d in summary["documents"] if not d["source_unchanged"]]
    lines += ["", "Source PDFs unchanged: " + ("yes, all checksums match." if not changed else
              "**NO** — " + ", ".join(map(_md, changed))), "",
              "Full evidence: `manifest.json`, `report.json`, `diagnostics/`.", ""]
    atomic_json(run_dir / "report.json", summary)
    atomic_bytes(run_dir / "report.md", "\n".join(lines).encode("utf-8"))
    return summary


def broken_links(files: dict) -> list[str]:
    """files maps POSIX relative paths to bytes; check export asset references."""
    problems = []
    for name, data in files.items():
        path = PurePosixPath(name)
        if path.parts[0] not in ("outputs", "review") or not path.name.startswith("document."):
            continue
        text = data.decode("utf-8", "replace")
        if path.suffix == ".json":
            targets = [a["path"] for a in json.loads(text).get("assets", [])]
        else:
            targets = _LINK.findall(text)
        for target in targets:
            resolved = (path.parent / target).as_posix()
            if ".." in PurePosixPath(target).parts or resolved not in files:
                problems.append(f"{name} -> {target}")
    return problems


def create_archive(run_dir: Path, destination: Path | None = None, extras: dict | None = None) -> Path:
    """One ZIP of deliverables; excludes _work, models and caches; verifies links.

    `extras` maps names under diagnostics/ to optional notebook setup reports.
    """
    run_dir = Path(run_dir).resolve()
    entries = {}
    for root_name in ARCHIVE_ROOTS:
        root = run_dir / root_name
        for path in ([root] if root.is_file() else sorted(root.rglob("*")) if root.is_dir() else []):
            relative = path.relative_to(run_dir)
            if path.is_symlink() or any((run_dir / Path(*relative.parts[:i])).is_symlink() for i in range(1, len(relative.parts))):
                raise ValueError(f"Refusing to archive a symlink: {relative.as_posix()}")
            if path.is_file():
                entries[relative.as_posix()] = path
    for name, path in (extras or {}).items():
        if path is not None and Path(path).is_file():
            arcname = f"diagnostics/{Path(name).name}"
            if Path(path).is_symlink() or arcname in entries:
                raise ValueError(f"Unsafe or colliding diagnostic file: {name}")
            entries[arcname] = Path(path)
    if "manifest.json" not in entries:
        raise ValueError("No run manifest; nothing to archive")
    destination = Path(destination or run_dir.parent).resolve()
    if destination.is_relative_to(run_dir):
        raise ValueError("Write the archive outside the run folder")
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"{run_dir.name}-results-{uuid.uuid4().hex[:8]}.zip"
    fd, temporary = tempfile.mkstemp(prefix=".zip-pending-", dir=destination)
    os.close(fd)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, path in entries.items():
                archive.write(path, arcname=f"{run_dir.name}/{name}")
            archive.writestr(f"{run_dir.name}/archive-index.json", json.dumps({
                "archive_version": "batch-1", "files": {n: sha256(p) for n, p in entries.items()},
                "limitation": "Diagnostics may contain private source content. Do not publish this archive automatically."}, indent=2))
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip() is not None:
                raise ValueError("ZIP CRC check failed")
            prefix = run_dir.name + "/"
            contents = {n[len(prefix):]: archive.read(n) for n in archive.namelist() if n.startswith(prefix)}
            if any(n.startswith("_work/") for n in contents):
                raise ValueError("Working files leaked into the archive")
            problems = broken_links(contents)
            if problems:
                raise ValueError("Broken relative asset links in archive: " + "; ".join(problems[:10]))
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return target


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Recompute reports and/or build the portable results ZIP for a run.")
    parser.add_argument("command", choices=("report", "zip"))
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--dest", type=Path)
    parser.add_argument("--extra", action="append", default=[], metavar="NAME=PATH")
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    if args.command == "report":
        print(json.dumps(write_reports(args.run)["counts"]))
        return
    extras = dict(item.split("=", 1) for item in args.extra)
    target = create_archive(args.run, args.dest, extras)
    if args.receipt:
        atomic_json(args.receipt, {"path": str(target), "sha256": sha256(target)})
    print(target)


if __name__ == "__main__":
    main()
