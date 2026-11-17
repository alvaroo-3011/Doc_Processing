"""Explicit preflight for a fresh isolated notebook worker; no model downloads."""

import argparse
import importlib.metadata
import os
from pathlib import Path
import platform
import sys
import traceback

from .storage import atomic_json


def check_runtime(output: Path) -> dict:
    report = {
        "status": "checking", "python": platform.python_version(),
        "executable": sys.executable, "prefix": sys.prefix,
        "base_prefix": sys.base_prefix, "isolated_mode": bool(sys.flags.isolated),
        "packages": {},
    }
    atomic_json(output, report)
    try:
        if not sys.flags.isolated or sys.prefix == sys.base_prefix:
            raise RuntimeError("Run preflight with the private environment's python -I")
        report["packages"] = {name: importlib.metadata.version(name) for name in (
            "guidance-pdf-converter", "numpy", "scipy", "scikit-learn", "torch",
            "torchvision", "marker-pdf", "surya-ocr", "pdfplumber", "Pillow",
        )}
        os.environ.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
        import numpy
        import scipy.linalg
        import sklearn.cluster
        import torch
        from PIL import Image
        from marker.converters.pdf import PdfConverter
        from marker.models import create_model_dict

        numpy_path = Path(numpy.__file__).resolve()
        report["numpy_file"] = str(numpy_path)
        if not numpy_path.is_relative_to(Path(sys.prefix).resolve()):
            raise RuntimeError("NumPy was imported from outside the private environment")
        if numpy.__version__ != report["packages"]["numpy"]:
            raise RuntimeError("Loaded NumPy and installed package versions disagree")
        # Exercise compiled modules as well as top-level imports, without models.
        assert numpy.arange(6).reshape(2, 3)[:, 1:].sum() == 12
        assert scipy.linalg.inv(numpy.eye(2)).shape == (2, 2)
        assert torch.ones(2).sum().item() == 2
        Image.new("RGB", (2, 2)).close()
        report["status"] = "passed"
    except BaseException as error:
        report["status"] = "interrupted" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "failed"
        report["error"] = {"type": type(error).__name__, "message": str(error),
                           "traceback": traceback.format_exc()}
        raise
    finally:
        atomic_json(output, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = check_runtime(args.output)
    print(f"Private worker preflight: {report['status']}; Python {report['python']}; NumPy {report['packages']['numpy']}")
    print(f"NumPy file: {report['numpy_file']}")


if __name__ == "__main__":
    main()
