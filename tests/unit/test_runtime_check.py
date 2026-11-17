"""Runtime-preflight failure evidence, without importing the model stack."""

import builtins
import json
from types import SimpleNamespace

import pytest

from pdf_converter import runtime_check


def test_preflight_rejects_kernel_execution_before_importing_numpy(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime_check, "sys", SimpleNamespace(
        executable="kernel", prefix="same", base_prefix="same", flags=SimpleNamespace(isolated=0)))
    target = tmp_path / "runtime-check.json"
    with pytest.raises(RuntimeError, match="private environment"):
        runtime_check.check_runtime(target)
    report = json.loads(target.read_text())
    assert report["status"] == "failed"
    assert report["packages"] == {}


def test_numpy_import_error_is_saved_before_document_processing(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime_check, "sys", SimpleNamespace(
        executable="worker", prefix="private", base_prefix="kernel", flags=SimpleNamespace(isolated=1)))
    monkeypatch.setattr(runtime_check.importlib.metadata, "version", lambda name: "fixture")
    original_import = builtins.__import__

    def poisoned_numpy(name, *args, **kwargs):
        if name == "numpy":
            raise ImportError("cannot import name '_slice' from 'numpy._core.umath'")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", poisoned_numpy)
    target = tmp_path / "runtime-check.json"
    with pytest.raises(ImportError, match="_slice"):
        runtime_check.check_runtime(target)
    report = json.loads(target.read_text())
    assert report["status"] == "failed"
    assert report["error"]["type"] == "ImportError"
    assert "_slice" in report["error"]["traceback"]
    assert not (tmp_path / "result").exists()
