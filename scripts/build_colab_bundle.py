"""Bundle only the M0 notebook, wheel and lock, never PDFs or model caches."""

from pathlib import Path
import argparse
import json
import re
import zipfile


def main():
    root = Path(__file__).resolve().parents[1]
    # The legacy probe stays tied to its own historical wheel, not the newer
    # single-document package version. Never bundle an incompatible selector.
    notebook = root / "notebooks/m0_feasibility_colab.ipynb"
    source = "\n".join("".join(c["source"]) for c in json.loads(notebook.read_text(encoding="utf-8"))["cells"])
    versions = set(re.findall(r"guidance_pdf_converter-([0-9.]+)-py3-none-any.whl", source))
    if len(versions) != 1:
        raise ValueError("Legacy notebook must select exactly one wheel version")
    version = versions.pop()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    paths = [root / f"dist/guidance_pdf_converter-{version}-py3-none-any.whl",
             root / "requirements-cpu.lock", root / "notebooks/m0_feasibility_colab.ipynb"]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    target = args.output or root / f"dist/m0-colab-bundle-{version}.zip"
    if target.exists():
        raise FileExistsError("Use a fresh bundle path; historical bundles are preserved")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, arcname=path.name)
    print(target)


if __name__ == "__main__":
    main()
