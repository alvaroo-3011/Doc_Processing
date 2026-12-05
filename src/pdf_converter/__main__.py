"""Minimal CLI: `python -m pdf_converter --input <folder> --format json|markdown`.

Prompts only for missing values when attached to a terminal; a complete or
non-interactive invocation never prompts. Exit codes: 0 all validated,
1 run/input/environment failure, 2 finished with documents not validated,
130 interrupted.
"""

import argparse
import os
from pathlib import Path
import sys

from . import __version__


def default_model_dir() -> Path:
    from .marker_adapter import MODEL_REVISION
    configured = os.environ.get("PDF_CONVERTER_MODEL_DIR")
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".cache" / "pdf-converter" / f"surya_layout2-{MODEL_REVISION[:12]}"


def build_parser():
    parser = argparse.ArgumentParser(prog="python -m pdf_converter", description="Convert a folder of digital PDFs to Markdown or JSON.")
    parser.add_argument("--input", help="Folder whose direct PDF files are converted (subfolders are not scanned)")
    parser.add_argument("--format", choices=("markdown", "json"))
    parser.add_argument("--output-root", help="Where the run folder is created (default: <input>_converted beside the input)")
    parser.add_argument("--exclude-footnotes", action="store_true", help="Omit confidently identified footnotes from exports")
    parser.add_argument("--exclude-references", action="store_true", help="Omit confidently identified references from exports")
    parser.add_argument("--resume", metavar="RUN_FOLDER", help="Continue an intact earlier run with unchanged inputs/settings")
    parser.add_argument("--model-dir", help="Pinned layout model folder (default: PDF_CONVERTER_MODEL_DIR or a user cache folder)")
    parser.add_argument("--download-models", action="store_true", help="Download/verify the pinned model and font before converting (network)")
    parser.add_argument("--zip", action="store_true", help="Also write one portable results ZIP beside the run folder")
    parser.add_argument("--evidence-dir", action="append", default=[], help=argparse.SUPPRESS)  # developer regression only
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _ask(prompt):
    try:
        return input(prompt)
    except EOFError:
        raise SystemExit(1)


def _ask_input(interactive, out):
    from .discovery import PreflightError, clean_path, preflight
    while True:
        text = _ask("Input folder: ")
        try:
            folder = clean_path(text)
            preflight(folder)
            return folder
        except PreflightError as error:
            print(error, file=out)
            if not interactive:
                raise


def _ask_format():
    while True:
        choice = _ask("Output format: 1 Markdown / 2 JSON: ").strip().casefold()
        if choice in ("1", "markdown", "md"):
            return "markdown"
        if choice in ("2", "json"):
            return "json"
        print("Please type 1 for Markdown or 2 for JSON.")


def _summary(manifest, run_dir, out):
    from .reporting import summarize
    s = summarize(manifest)
    c = s["counts"]
    print(f"{len(s['documents'])} PDFs processed: {c['validated']} validated, {c['needs_review']} needs review, "
          f"{c['failed']} failed, {c['unsupported']} unsupported.", file=out)
    print("Validated means the automatic checks passed; it is not a manual accuracy guarantee.", file=out)
    for d in s["documents"]:
        if d["status"] != "validated":
            pages = f" - PDF pages {', '.join(map(str, d['flagged_pages'][:8]))}" if d["flagged_pages"] else ""
            print(f"Review: {d['filename']} - {d['status']}{pages}", file=out)
    run_dir = Path(run_dir).resolve()
    print(f"Results: {run_dir}", file=out)
    print(f"Report: {run_dir / 'report.md'}", file=out)


def main(argv=None, *, stdin=None, out=None) -> int:
    from .config import ExportOptions
    stdin, out = stdin or sys.stdin, out or sys.stdout
    args = build_parser().parse_args(argv)
    interactive = stdin.isatty()
    progress = lambda message: print(message, file=out, flush=True)
    from . import batch
    from .discovery import PreflightError, clean_path
    run_dir = None
    try:
        if args.evidence_dir:
            model_dir, evidence = None, args.evidence_dir
        else:
            model_dir, evidence = Path(args.model_dir).expanduser() if args.model_dir else default_model_dir(), None
            if args.download_models:
                from .marker_adapter import prepare_model
                progress(f"Downloading/verifying the pinned layout model and font into {model_dir} (setup network traffic).")
                prepare_model(model_dir)
        if args.resume:
            if args.input or args.format or args.output_root or args.exclude_footnotes or args.exclude_references:
                print("--resume reuses the run's saved input and settings; do not combine it with other conversion options.", file=out)
                return 1
            run_dir = clean_path(args.resume)
            manifest = batch.resume_run(run_dir, model_dir=model_dir, evidence_dirs=evidence, progress=progress)
        else:
            if args.input is None and not interactive:
                print("Missing --input (non-interactive mode never prompts).", file=out)
                return 1
            if args.format is None and not interactive:
                print("Missing --format markdown|json (non-interactive mode never prompts).", file=out)
                return 1
            folder = clean_path(args.input) if args.input else _ask_input(interactive, out)
            fmt = args.format or _ask_format()
            options = ExportOptions(fmt, not args.exclude_footnotes, not args.exclude_references)
            output_root = clean_path(args.output_root) if args.output_root else None
            try:
                target = output_root or batch.default_output_root(Path(folder).resolve())
                target.mkdir(parents=True, exist_ok=True)
            except OSError as error:
                if not interactive or args.output_root:
                    raise
                print(f"Cannot create {target}: {error}", file=out)
                output_root = clean_path(_ask("Alternative output folder: "))
            manifest = batch.convert_folder(folder, options, output_root=output_root, model_dir=model_dir,
                                            evidence_dirs=evidence, progress=progress)
            run_dir = Path(output_root or batch.default_output_root(Path(folder).resolve())) / manifest["run_id"]
        _summary(manifest, run_dir, out)
        if args.zip:
            from .reporting import create_archive
            progress(f"ZIP: {create_archive(run_dir)}")
        return batch.exit_code(manifest)
    except KeyboardInterrupt as error:
        where = getattr(error, "run_dir", run_dir)
        print("\nInterrupted. Completed documents are kept." + (f" Resume with: --resume \"{where}\"" if where else ""), file=out)
        return 130
    except (PreflightError, batch.RunIdentityError, batch.EnvironmentFailure, ValueError, OSError) as error:
        where = getattr(error, "run_dir", None)
        print(f"Error: {error}", file=out)
        if where:
            print(f"Completed work is kept in {where}. After fixing the problem, resume with: --resume \"{where}\"", file=out)
        return 1


if __name__ == "__main__":
    sys.exit(main())
