"""Compile/execute real new notebook cells without a Google session or models."""

import builtins
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import tomllib
import zipfile

import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = ROOT / "notebooks/convert_single_pdf_colab.ipynb"


def source(cid):
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    return "".join(next(c for c in notebook["cells"] if c["id"] == cid)["source"])


def test_notebook_format_clean_outputs_and_syntax():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(notebook)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            assert cell.outputs == [] and cell.execution_count is None
            compile(cell.source, cell.id, "exec")
    assert "pdf_converter.colab" in source("single-convert")
    assert "pdf_converter.feasibility" not in source("single-convert")


@pytest.mark.parametrize("version,supported", [((3, 12, 10), True), ((3, 13, 16), True), ((3, 11, 9), False), ((3, 14, 0), False)])
def test_setup_never_imports_core_in_kernel_and_resets_old_selections(tmp_path, version, supported):
    version_string = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    uploads = {f"guidance_pdf_converter-{version_string}-py3-none-any.whl": b"fixture", "requirements-cpu.lock": (ROOT / "requirements-cpu.lock").read_bytes()}
    commands = []
    real_import = builtins.__import__
    def importer(name, *args, **kwargs):
        if name in ("pdf_converter", "numpy", "marker", "torch", "sklearn"):
            pytest.fail("Kernel must not import conversion dependencies")
        if name == "sys": return SimpleNamespace(version_info=version, version="fixture", executable="kernel-python")
        if name == "google.colab": return SimpleNamespace(files=SimpleNamespace(upload=lambda: uploads))
        if name == "subprocess": return SimpleNamespace(check_call=lambda cmd, **kw: commands.append((cmd, kw)))
        return real_import(name, *args, **kwargs)
    ns = {"__builtins__": dict(vars(builtins), __import__=importer), "pdf_path": Path("old.pdf"), "output_format": "json"}
    cell = source("single-setup").replace("dir='/content'", f"dir={str(tmp_path)!r}")
    if not supported:
        with pytest.raises(RuntimeError, match="supports Python"):
            exec(compile(cell, "setup", "exec"), ns)
        assert commands == []
        return
    exec(compile(cell, "setup", "exec"), ns)
    assert ns["pdf_path"] is None and ns["output_format"] is None
    assert len(commands) == 5 and "--target" in commands[0][0]
    worker = str(ns["worker_python"])
    assert commands[-1][0][:4] == [worker, "-I", "-m", "pdf_converter.runtime_check"]
    assert all(c[c.index("--python") + 1] == worker for c, _ in commands[2:4])


def test_setup_install_failure_is_captured_and_downloadable_without_worker(tmp_path):
    uploads = {"guidance_pdf_converter-0.2.0-py3-none-any.whl": b"fixture", "requirements-cpu.lock": (ROOT / "requirements-cpu.lock").read_bytes()}
    downloads = []
    real_import = builtins.__import__
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])
    def importer(name, *args, **kwargs):
        if name == "google.colab": return SimpleNamespace(files=SimpleNamespace(upload=lambda: uploads, download=lambda p: downloads.append(p)))
        if name == "subprocess": return SimpleNamespace(check_call=fail)
        return real_import(name, *args, **kwargs)
    ns = {"__builtins__": dict(vars(builtins), __import__=importer)}
    cell = source("single-setup").replace("dir='/content'", f"dir={str(tmp_path)!r}")
    with pytest.raises(subprocess.CalledProcessError):
        exec(compile(cell, "setup", "exec"), ns)
    assert json.loads(ns["setup_error_path"].read_text())["status"] == "failed"
    exec(compile(source("single-download"), "download", "exec"), ns)
    with zipfile.ZipFile(downloads[0]) as z:
        assert z.namelist() == ["diagnostics/setup-error.json"]


@pytest.mark.parametrize("cell", ["single-models", "single-upload", "single-convert", "single-download"])
def test_out_of_order_cells_fail_clearly(cell):
    with pytest.raises(RuntimeError):
        exec(compile(source(cell), cell, "exec"), {})


@pytest.mark.parametrize("fmt,footnotes,references", [("markdown", True, True), ("json", False, True), ("markdown", True, False), ("json", False, False)])
def test_choices_reach_shared_worker_not_kernel(tmp_path, fmt, footnotes, references):
    session = tmp_path / "session"
    session.mkdir()
    pdf = session / "paper.pdf"
    pdf.write_bytes(b"fixture")
    commands = []
    ns = {"session": session, "pdf_path": pdf, "model_ready": True, "worker_python": tmp_path / "worker",
          "model_dir": tmp_path / "models", "subprocess": SimpleNamespace(check_call=lambda c: commands.append(c)), "json": json}
    choices = source("single-options").replace("output_format = 'markdown'", f"output_format = {fmt!r}")
    choices = choices.replace("include_footnotes = True", f"include_footnotes = {footnotes}")
    choices = choices.replace("include_references = True", f"include_references = {references}")
    exec(compile(choices, "options", "exec"), ns)
    exec(compile(source("single-convert"), "convert", "exec"), ns)
    c = commands[0]
    assert c[:5] == [str(ns["worker_python"]), "-I", "-m", "pdf_converter.colab", "run"]
    assert c[c.index("--format") + 1] == fmt
    assert ("--exclude-footnotes" in c) == (not footnotes)
    assert ("--exclude-references" in c) == (not references)


@pytest.mark.parametrize("filename", ["../escape.pdf", "C:\\evil.pdf", "a/b.pdf", "wrong.txt"])
def test_upload_rejects_paths_or_non_pdf(tmp_path, filename):
    ns = {"session": tmp_path, "model_ready": True, "Path": Path,
          "files": SimpleNamespace(upload=lambda: {filename: b"fixture"})}
    with pytest.raises(ValueError):
        exec(compile(source("single-upload"), "upload", "exec"), ns)


def test_upload_does_not_replace_previous_bytes(tmp_path):
    (tmp_path / "inputs").mkdir()
    original = tmp_path / "inputs/paper.pdf"
    original.write_bytes(b"original")
    ns = {"session": tmp_path, "model_ready": True, "Path": Path,
          "files": SimpleNamespace(upload=lambda: {"paper.pdf": b"different"})}
    with pytest.raises(RuntimeError, match="different bytes"):
        exec(compile(source("single-upload"), "upload", "exec"), ns)
    assert original.read_bytes() == b"original"
