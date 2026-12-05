"""Build a versioned single-PDF Colab bundle without replacing older artifacts."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import tomllib
import zipfile


def build_bundle(root: Path, target: Path | None = None, *, notebook_name: str = "convert_single_pdf_colab.ipynb",
                 quickstart: str = "docs/colab-quickstart.md", workflow: str = "single-document-m1-m2",
                 required_modules=("pdf_converter/colab.py",), suffix: str = "") -> Path:
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    wheel = root / f"dist/guidance_pdf_converter-{version}-py3-none-any.whl"
    notebook = root / "notebooks" / notebook_name
    paths = {wheel.name: wheel, notebook.name: notebook,
             "requirements-cpu.lock": root / "requirements-cpu.lock",
             "START_HERE.md": root / quickstart}
    for path in paths.values():
        if not path.is_file():
            raise FileNotFoundError(path)
    parsed = json.loads(notebook.read_text(encoding="utf-8"))
    source = "\n".join("".join(c["source"]) for c in parsed["cells"])
    if set(re.findall(r"guidance_pdf_converter-[0-9.]+-py3-none-any.whl", source)) != {wheel.name}:
        raise ValueError("Notebook and wheel versions disagree")
    lock_hash = hashlib.sha256(paths["requirements-cpu.lock"].read_bytes()).hexdigest()
    if lock_hash not in source:
        raise ValueError("Notebook lock identity differs from bundled lock")
    for cell in parsed["cells"]:
        if cell["cell_type"] == "code":
            if cell.get("outputs") or cell.get("execution_count") is not None:
                raise ValueError("Distribute an unexecuted notebook without private outputs")
            compile("".join(cell["source"]), cell["id"], "exec")
    with zipfile.ZipFile(wheel) as package:
        if package.testzip() is not None or not {*required_modules, "pdf_converter/schemas/document-v1.schema.json"} <= set(package.namelist()):
            raise ValueError("Wheel is incomplete or corrupt")
    target = target or root / f"dist/pdf-converter-colab{suffix}-{version}.zip"
    if target.exists():
        raise FileExistsError("Use a new ZIP path; earlier bundles must remain intact")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".colab-bundle-", dir=target.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, path in paths.items():
                archive.write(path, arcname=name)
            index = {"app_version": version, "workflow": workflow, "actual_colab_tested": False,
                     "files": {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()}}
            archive.writestr("bundle-index.json", json.dumps(index, indent=2))
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip() is not None:
                raise ValueError("Bundle CRC check failed")
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(build_bundle(Path(__file__).resolve().parents[1], args.output))
