"""Folder preflight before any model work: direct PDFs only, deterministic order.

Never reads PDF metadata or trusts filenames as paths. Document keys are safe
labels plus a source-hash prefix, so case/Unicode/reserved names cannot collide
or escape the run directory.
"""

from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

from .storage import sha256


class PreflightError(ValueError):
    """An actionable input problem found before expensive work."""


@dataclass(frozen=True)
class InputDocument:
    key: str
    filename: str
    path: Path
    sha256: str
    size: int


def clean_path(text: str) -> Path:
    """Accept pasted paths with surrounding quotes/whitespace (spaces/Unicode intact)."""
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    if not text:
        raise PreflightError("No input folder was given.")
    return Path(text).expanduser()


def safe_label(stem: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode()
    label = re.sub(r"[^A-Za-z0-9]+", "-", ascii_text).strip("-").lower()[:40].strip("-")
    return label or "document"


def preflight(input_dir) -> dict:
    """Return {documents, subfolders} or raise PreflightError listing every problem."""
    folder = clean_path(input_dir) if isinstance(input_dir, str) else Path(input_dir).expanduser()
    if not folder.exists():
        raise PreflightError(f"Input folder does not exist: {folder}")
    if not folder.is_dir():
        raise PreflightError(f"Input path is not a folder: {folder}")
    folder = folder.resolve()
    entries = sorted(folder.iterdir(), key=lambda p: (p.name.casefold(), p.name))
    subfolders = [p.name for p in entries if p.is_dir()]
    files = [p for p in entries if not p.is_dir()]
    # Ignore only OS bookkeeping files that users never intend as inputs.
    ignored = {"desktop.ini", "thumbs.db", ".ds_store"}
    files = [p for p in files if p.name.casefold() not in ignored]
    others = [p.name for p in files if p.suffix.casefold() != ".pdf" or not p.is_file()]
    if others:
        raise PreflightError("Only PDF files can be converted. Remove or move these files, then retry: "
                             + ", ".join(others))
    pdfs = [p for p in files if p.suffix.casefold() == ".pdf"]
    if not pdfs:
        detail = f" Subfolders are not scanned: {', '.join(subfolders)}." if subfolders else ""
        raise PreflightError(f"No PDF files found directly in {folder}.{detail}")
    documents, used = [], set()
    for path in pdfs:
        digest = sha256(path)
        key = f"{safe_label(path.stem)}-{digest[:12]}"
        index = 2
        while key.casefold() in used:  # same label and bytes, e.g. A.pdf and a.PDF
            key = f"{safe_label(path.stem)}-{digest[:12]}-{index}"
            index += 1
        used.add(key.casefold())
        documents.append(InputDocument(key, path.name, path, digest, path.stat().st_size))
    return {"folder": folder, "documents": documents, "subfolders": subfolders}


def check_output_location(input_folder: Path, output_root: Path) -> None:
    input_folder, output_root = Path(input_folder).resolve(), Path(output_root).resolve()
    if output_root == input_folder or output_root.is_relative_to(input_folder):
        raise PreflightError("The output folder must not be inside the input folder.")
