"""Exercise actual notebook cells without network, models or a Colab runtime."""

import builtins
import hashlib
import json
from pathlib import Path
import subprocess
import re
import sys
from types import SimpleNamespace
import tomllib
import zipfile

from packaging.specifiers import SpecifierSet
import pytest

ROOT = Path(__file__).resolve().parents[2]


def cell_source(cell_id):
    notebook = json.loads((ROOT / "notebooks/m0_feasibility_colab.ipynb").read_text(encoding="utf-8"))
    return "".join(next(cell for cell in notebook["cells"] if cell["id"] == cell_id)["source"])


@pytest.mark.parametrize("version,supported", [
    ((3, 12, 10), True), ((3, 13, 16), True),
    ((3, 11, 14), False), ((3, 14, 0), False),
])
def test_setup_uses_private_worker_not_the_colab_kernel(tmp_path, version, supported):
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    # This historical M0 notebook intentionally retains its own old wheel.
    wheel = re.findall(r"guidance_pdf_converter-[0-9.]+-py3-none-any.whl", cell_source("m0-01"))[0]
    uploads = {wheel: b"fixture wheel", "requirements-cpu.lock": b"fixture lock"}
    commands = []
    fake_sys = SimpleNamespace(version_info=version, version=".".join(map(str, version)), executable="kernel-python")
    real_import = builtins.__import__

    def check_call(command, **kwargs):
        commands.append((command, kwargs))
        return 0

    def import_for_setup(name, *args, **kwargs):
        if name in ("numpy", "scipy", "sklearn", "marker", "pdf_converter"):
            raise ImportError("Poisoned notebook kernel: this must run in the worker")
        if name == "sys":
            return fake_sys
        if name == "subprocess":
            return SimpleNamespace(check_call=check_call)
        if name == "google.colab":
            return SimpleNamespace(files=SimpleNamespace(upload=lambda: uploads))
        return real_import(name, *args, **kwargs)

    # Map only Colab's session root into the test sandbox.
    source = cell_source("m0-01").replace("dir='/content'", f"dir={str(tmp_path)!r}")
    namespace = {"__builtins__": dict(vars(builtins), __import__=import_for_setup)}
    if not supported:
        with pytest.raises(RuntimeError, match="supports Python"):
            exec(compile(source, "colab-setup", "exec"), namespace)
        assert not commands
        return
    exec(compile(source, "colab-setup", "exec"), namespace)
    assert len(commands) == 5
    assert "--target" in commands[0][0]  # uv alone is installed privately
    worker = str(namespace["worker_python"])
    assert worker != fake_sys.executable
    for command, _ in commands[2:4]:
        assert command[command.index("--python") + 1] == worker
    assert commands[4][0][:4] == [worker, "-I", "-m", "pdf_converter.runtime_check"]
    assert Path(commands[3][0][-1]).name == wheel
    assert (namespace["bundle"] / wheel).read_bytes() == uploads[wheel]
    assert Path(commands[1][0][0]).parent == namespace["bundle"] / "bootstrap" / "bin"
    assert commands[1][1]["env"]["UV_CACHE_DIR"] == str(namespace["bundle"] / "uv-cache")


def test_package_metadata_accepts_the_reported_colab_python():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert "3.13.16" in SpecifierSet(project["requires-python"])


@pytest.fixture
def conversion_namespace(tmp_path):
    pdf = tmp_path / "manual.pdf"
    pdf.write_bytes(b"same source")
    return {
        "session": tmp_path, "pdf_path": pdf, "worker_python": tmp_path / "worker/python",
        "model_dir": tmp_path / "models", "Path": Path, "json": json, "hashlib": hashlib,
    }


@pytest.mark.parametrize("status", ["failed", "needs_review", "interrupted"])
def test_rerun_preserves_original_outcome_without_new_attempt(conversion_namespace, status):
    ns = conversion_namespace
    result = ns["session"] / "result"
    result.mkdir()
    manifest = result / "manifest.json"
    saved = {"status": status, "source": {"filename": ns["pdf_path"].name,
             "sha256": hashlib.sha256(ns["pdf_path"].read_bytes()).hexdigest()},
             "error": {"type": "ImportError", "message": "cannot import name '_slice'"}}
    manifest.write_text(json.dumps(saved), encoding="utf-8")
    before = manifest.read_bytes()
    ns["subprocess"] = SimpleNamespace(check_call=lambda *a, **kw: pytest.fail("Must not retry"))
    exec(compile(cell_source("m0-07"), "convert", "exec"), ns)
    assert manifest.read_bytes() == before
    assert ns["manifest"] == saved


def test_no_manifest_in_existing_directory_is_not_overwritten(conversion_namespace):
    ns = conversion_namespace
    (ns["session"] / "result").mkdir()
    with pytest.raises(RuntimeError, match="without a manifest"):
        exec(compile(cell_source("m0-07"), "convert", "exec"), ns)


def test_cached_result_cannot_be_misattributed_to_changed_input(conversion_namespace):
    ns = conversion_namespace
    result = ns["session"] / "result"
    result.mkdir()
    (result / "manifest.json").write_text(json.dumps({"source": {"filename": "other.pdf", "sha256": "x"}}))
    with pytest.raises(RuntimeError, match="different input"):
        exec(compile(cell_source("m0-07"), "convert", "exec"), ns)


def test_fresh_conversion_is_a_separate_isolated_process(conversion_namespace):
    ns = conversion_namespace
    commands = []
    ns["subprocess"] = SimpleNamespace(check_call=lambda command: commands.append(command),
                                       CalledProcessError=subprocess.CalledProcessError)
    exec(compile(cell_source("m0-07"), "convert", "exec"), ns)
    assert commands[0][:5] == [str(ns["worker_python"]), "-I", "-m", "pdf_converter.feasibility", "run"]


def test_download_after_preflight_failure_excludes_models_and_environment(tmp_path):
    bundle = tmp_path / "bundle"
    session = bundle / "session"
    (session / "models").mkdir(parents=True)
    (session / "models/private-weights.pth").write_bytes(b"weights")
    (bundle / "runtime-check.json").write_text(json.dumps({"status": "failed", "error": "_slice"}))
    downloads = []
    ns = {"session": session, "bundle": bundle,
          "files": SimpleNamespace(download=lambda path: downloads.append(path))}
    exec(compile(cell_source("m0-09"), "download", "exec"), ns)
    with zipfile.ZipFile(downloads[0]) as archive:
        assert archive.namelist() == ["diagnostics/runtime-check.json"]
        assert json.loads(archive.read(archive.namelist()[0]))["status"] == "failed"


def test_worker_ignores_pythonpath_injected_by_notebook_kernel(tmp_path):
    import os

    (tmp_path / "pdf_converter.py").write_text("raise RuntimeError('kernel shadow module')")
    subprocess.run([sys.executable, "-I", "-c", "import pdf_converter; print(pdf_converter.__file__)"],
                   env=dict(os.environ, PYTHONPATH=str(tmp_path)), check=True, capture_output=True)
