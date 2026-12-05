"""Batch notebook cells executed with simulated Colab/subprocess; no models or Google."""

import builtins
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = ROOT / "notebooks/convert_pdfs_colab.ipynb"
build_bundle = __import__("runpy").run_path(str(ROOT / "scripts/build_colab_batch_bundle.py"))["build_bundle"]


def source(cid):
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    return "".join(next(c for c in notebook["cells"] if c["id"] == "batch-" + cid)["source"])


def test_notebook_is_clean_thin_and_uses_shared_cli():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(notebook)
    text = "\n".join(c.source for c in notebook.cells)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            assert cell.outputs == [] and cell.execution_count is None
            compile(cell.source, cell.id, "exec")
    assert "'-m', 'pdf_converter'," in source("convert") and "drive.mount" not in text
    assert "import pdf_converter" not in text and "from pdf_converter" not in text
    version = __import__("tomllib").loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert f"guidance_pdf_converter-{version}-py3-none-any.whl" in source("setup")


class Recorder:
    def __init__(self, interrupt=False):
        self.commands, self.signals, self.interrupt = [], [], interrupt

    def Popen(self, command, **kwargs):
        self.commands.append(command)
        recorder = self

        class Worker:
            def __init__(self):
                self.waits = 0

            def wait(self):
                self.waits += 1
                if recorder.interrupt and self.waits == 1:
                    raise KeyboardInterrupt
                return 2

            def send_signal(self, sig):
                recorder.signals.append(sig)

        return Worker()


def namespace(tmp_path, uploads=None, recorder=None):
    session = tmp_path / "session"
    session.mkdir(exist_ok=True)
    recorder = recorder or Recorder()
    return {"Path": Path, "json": json, "session": session, "bundle": tmp_path, "model_ready": True,
            "package_ready": True, "worker_python": tmp_path / "python", "model_dir": session / "models",
            "health_path": tmp_path / "runtime-check.json", "setup_error_path": tmp_path / "setup-error.json",
            "files": SimpleNamespace(upload=lambda: dict(uploads or {}), download=lambda p: None),
            "subprocess": SimpleNamespace(Popen=recorder.Popen, DEVNULL=-3, check_call=lambda c: recorder.commands.append(c)),
            "output_format": "json", "include_footnotes": True, "include_references": False}, recorder


def run(cell, ns):
    exec(compile(source(cell), cell, "exec"), ns)


def test_upload_accepts_many_pdfs_rejects_others_without_saving(tmp_path):
    ns, _ = namespace(tmp_path, {"a.pdf": b"a", "B.PDF": b"b"})
    run("upload", ns)
    inputs = ns["session"] / "inputs"
    assert sorted(p.name for p in inputs.iterdir()) == ["B.PDF", "a.pdf"]
    ns["files"] = SimpleNamespace(upload=lambda: {"c.pdf": b"c", "notes.txt": b"x"})
    with pytest.raises(ValueError, match="notes.txt"):
        run("upload", ns)
    assert not (inputs / "c.pdf").exists()
    ns["files"] = SimpleNamespace(upload=lambda: {"a.pdf": b"changed"})
    with pytest.raises(RuntimeError, match="different bytes"):
        run("upload", ns)
    (ns["session"] / "results" / "run").mkdir(parents=True)
    ns["files"] = SimpleNamespace(upload=lambda: pytest.fail("must refuse before uploading"))
    with pytest.raises(RuntimeError, match="cannot change"):
        run("upload", ns)


def test_convert_starts_fresh_then_continues_same_run_and_refuses_changed_settings(tmp_path):
    ns, recorder = namespace(tmp_path, {"a.pdf": b"a"})
    run("upload", ns)
    run("convert", ns)
    fresh = recorder.commands[-1]
    assert fresh[1:4] == ["-I", "-m", "pdf_converter"] and "--exclude-references" in fresh
    assert "--exclude-footnotes" not in fresh and fresh[fresh.index("--format") + 1] == "json"
    run_dir = ns["session"] / "results" / "20261205T000000Z-abcd"
    run_dir.mkdir(parents=True)
    (run_dir / "manifest.json").write_text(json.dumps({"options": {"format": "json", "include_footnotes": True, "include_references": False}}))
    run("convert", ns)
    assert recorder.commands[-1][3:6] == ["pdf_converter", "--resume", str(run_dir)]
    ns["output_format"] = "markdown"
    with pytest.raises(RuntimeError, match="different settings"):
        run("convert", ns)
    assert len(recorder.commands) == 2


def test_interrupt_stops_worker_before_cell_returns(tmp_path):
    import signal
    ns, recorder = namespace(tmp_path, {"a.pdf": b"a"}, Recorder(interrupt=True))
    run("upload", ns)
    with pytest.raises(KeyboardInterrupt):
        run("convert", ns)
    assert recorder.signals == [signal.SIGINT]


def test_download_uses_run_archive_or_setup_diagnostics(tmp_path):
    ns, recorder = namespace(tmp_path)
    ns["health_path"].write_text("{}")
    downloaded = []
    ns["files"] = SimpleNamespace(download=downloaded.append)
    run("download", ns)
    with zipfile.ZipFile(downloaded[0]) as z:
        assert z.namelist() == ["diagnostics/runtime-check.json"]
    run_dir = ns["session"] / "results" / "run"
    run_dir.mkdir(parents=True)
    ns["worker_python"].write_bytes(b"")
    archive =ns["session"] / "downloads" / "x.zip"
    archive.parent.mkdir()
    archive.write_bytes(b"zip")
    (ns["session"] / "download-receipt.json").write_text(json.dumps({"path": str(archive)}))
    run("download", ns)
    command = recorder.commands[-1]
    assert command[1:5] == ["-I", "-m", "pdf_converter.reporting", "zip"] and str(run_dir) in command
    assert downloaded[-1] == str(archive)


def test_batch_bundle_contents(tmp_path):
    import shutil
    for relative in ("notebooks", "docs", "dist"):
        (tmp_path / relative).mkdir()
    for relative in ("pyproject.toml", "requirements-cpu.lock", "notebooks/convert_pdfs_colab.ipynb", "docs/colab-batch-quickstart.md"):
        shutil.copyfile(ROOT / relative, tmp_path / relative)
    version = __import__("tomllib").loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    with zipfile.ZipFile(tmp_path / f"dist/guidance_pdf_converter-{version}-py3-none-any.whl", "w") as z:
        for name in ("__main__", "batch", "reporting", "discovery"):
            z.writestr(f"pdf_converter/{name}.py", "# fake")
        z.writestr("pdf_converter/schemas/document-v1.schema.json", "{}")
    archive = build_bundle(tmp_path)
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist()) == {f"guidance_pdf_converter-{version}-py3-none-any.whl", "requirements-cpu.lock",
                                     "convert_pdfs_colab.ipynb", "START_HERE.md", "bundle-index.json"}
        assert json.loads(z.read("bundle-index.json"))["workflow"] == "batch-m3-m4"
    with pytest.raises(FileExistsError):
        build_bundle(tmp_path)
