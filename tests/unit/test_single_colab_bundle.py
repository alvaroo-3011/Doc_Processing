"""Bundle identity, privacy and non-overwrite checks, independent of dist/."""

import json
from pathlib import Path
import runpy
import shutil
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
build_bundle = runpy.run_path(str(ROOT / "scripts/build_single_colab_bundle.py"))["build_bundle"]


@pytest.fixture
def bundle_tree(tmp_path):
    for relative in ("notebooks", "docs", "dist"):
        (tmp_path / relative).mkdir()
    for relative in ("pyproject.toml", "requirements-cpu.lock", "notebooks/convert_single_pdf_colab.ipynb", "docs/colab-quickstart.md"):
        shutil.copyfile(ROOT / relative, tmp_path / relative)
    with zipfile.ZipFile(tmp_path / "dist/guidance_pdf_converter-0.1.1-py3-none-any.whl", "w") as z:
        z.writestr("pdf_converter/colab.py", "# fake wheel for bundle validation only")
        z.writestr("pdf_converter/schemas/document-v1.schema.json", "{}")
    return tmp_path


def test_bundle_contents_and_historical_artifact_preservation(bundle_tree):
    archive = build_bundle(bundle_tree)
    before = archive.read_bytes()
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == {"guidance_pdf_converter-0.1.1-py3-none-any.whl", "requirements-cpu.lock", "convert_single_pdf_colab.ipynb", "START_HERE.md", "bundle-index.json"}
        assert json.loads(z.read("bundle-index.json"))["actual_colab_tested"] is False
    with pytest.raises(FileExistsError):
        build_bundle(bundle_tree)
    assert archive.read_bytes() == before


def test_wrong_lock_cannot_be_shipped_as_tested_pins(bundle_tree):
    (bundle_tree / "requirements-cpu.lock").write_text("changed pins")
    with pytest.raises(ValueError, match="lock identity"):
        build_bundle(bundle_tree)


def test_notebook_outputs_not_shipped(bundle_tree):
    path = bundle_tree / "notebooks/convert_single_pdf_colab.ipynb"
    n = json.loads(path.read_text(encoding="utf-8"))
    next(c for c in n["cells"] if c["cell_type"] == "code")["execution_count"] = 1
    path.write_text(json.dumps(n), encoding="utf-8")
    with pytest.raises(ValueError, match="unexecuted"):
        build_bundle(bundle_tree)
