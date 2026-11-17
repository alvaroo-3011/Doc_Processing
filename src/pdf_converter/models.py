"""The installed JSON schema is the public contract, not Marker's model classes."""

from importlib.resources import files
import json

from .config import SCHEMA_VERSION


def schema() -> dict:
    return json.loads(files("pdf_converter").joinpath("schemas/document-v1.schema.json").read_text(encoding="utf-8"))


def schema_errors(document: dict) -> list[str]:
    from jsonschema import Draft202012Validator

    return [f"{'/'.join(map(str, e.absolute_path)) or '/'}: {e.message}"
            for e in Draft202012Validator(schema()).iter_errors(document)]


def finding(code: str, message: str, *, severity="blocking", stage="validation",
            page=None, block=None, evidence=None) -> dict:
    return {"code": code, "severity": severity, "stage": stage,
            "page_number": page, "block_id": block, "message": message,
            "evidence": evidence or {}}


def blocks(document):
    for page in document["pages"]:
        yield from page["blocks"]

