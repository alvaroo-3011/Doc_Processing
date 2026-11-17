"""Small, immutable public settings; importing these never loads models."""

from dataclasses import dataclass
import hashlib
from importlib.resources import files
import json


SCHEMA_VERSION = "1.0"
PROFILE = {
    "id": "preservation-experimental-1",
    "calibrated": False,
    "region_iou_minimum": 0.5,
    "ambiguous_overlap_minimum": 0.2,
    "text_policy": "report every missing NFKC token, including punctuation and multiplicity",
    "table_policy": "mutual unique regional match, compare grid and ordered cells/columns; never auto-replace",
    "limitation": "Provisional matching thresholds; all documents remain needs_review until calibration/evaluation.",
}


def profile_identity() -> dict:
    return {**PROFILE, "sha256": hashlib.sha256(
        json.dumps(PROFILE, sort_keys=True).encode()).hexdigest()}


def implementation_identity() -> dict:
    """Version alone cannot distinguish working-tree changes between checks."""
    root = files("pdf_converter")
    names = [item.name for item in root.iterdir() if item.name.endswith(".py")]
    names.append("schemas/document-v1.schema.json")
    checksums = {name: hashlib.sha256(root.joinpath(name).read_bytes()).hexdigest() for name in sorted(names)}
    return {"files": checksums, "sha256": hashlib.sha256(json.dumps(checksums, sort_keys=True).encode()).hexdigest()}


@dataclass(frozen=True)
class ExportOptions:
    format: str = "json"
    include_footnotes: bool = True
    include_references: bool = True

    def __post_init__(self):
        if self.format not in ("json", "markdown"):
            raise ValueError("Output format must be json or markdown")
        if type(self.include_footnotes) is not bool or type(self.include_references) is not bool:
            raise TypeError("Exclusion flags must be bool")

