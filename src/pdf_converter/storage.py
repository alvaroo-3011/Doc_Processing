"""Small, atomic artifact operations shared by the feasibility probe."""

import hashlib
import json
import os
from pathlib import Path
import tempfile


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def atomic_json(path: Path, data: object) -> None:
    atomic_bytes(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def asset_name(name: str) -> str:
    """Marker image keys are filenames, never paths supplied by a PDF."""
    import re

    if not re.fullmatch(r"[A-Za-z0-9_-]+\.(?:png|jpe?g|webp)", name, re.I):
        raise ValueError(f"Unsafe or unsupported image filename: {name!r}")
    if re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", name.rsplit(".", 1)[0], re.I):
        raise ValueError(f"Reserved image filename: {name!r}")
    return name
