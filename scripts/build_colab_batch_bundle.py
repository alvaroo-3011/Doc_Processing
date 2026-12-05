"""Build the versioned batch (M3/M4) Colab bundle; never replaces older bundles."""

import argparse
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
_build = runpy.run_path(str(ROOT / "scripts/build_single_colab_bundle.py"))["build_bundle"]


def build_bundle(root: Path = ROOT, target: Path | None = None) -> Path:
    return _build(root, target, notebook_name="convert_pdfs_colab.ipynb", quickstart="docs/colab-batch-quickstart.md",
                  workflow="batch-m3-m4", required_modules=("pdf_converter/__main__.py", "pdf_converter/batch.py",
                  "pdf_converter/reporting.py", "pdf_converter/discovery.py"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    print(build_bundle(ROOT, parser.parse_args().output))
