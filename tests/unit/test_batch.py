"""M3 batch/recovery/resume lifecycle with fake extraction; no model imports.

Fake PDFs carry a directive in their bytes so source collection and extraction
can be steered per document. Marker and pdfplumber are never imported here.
"""

import io
import json
from pathlib import Path
import zipfile

import pytest

from pdf_converter import batch
from pdf_converter.batch import EnvironmentFailure, RunIdentityError, convert_folder, exit_code, resume_run
from pdf_converter.config import ExportOptions
from pdf_converter.discovery import PreflightError, check_output_location, clean_path, preflight
from pdf_converter.marker_adapter import MarkerEvidence
from pdf_converter.reporting import broken_links, create_archive
from pdf_converter.storage import sha256


def png():
    from PIL import Image
    data = io.BytesIO()
    Image.new("RGB", (3, 2), "blue").save(data, format="PNG")
    return data.getvalue()


class Fakes:
    """Per-filename behaviour queue for the patched extractor."""

    def __init__(self):
        self.calls, self.plan = [], {}

    def extract(self, pdf, model_dir):
        name = Path(pdf).read_bytes().decode()
        self.calls.append(name)
        queue = self.plan.get(name, [])
        action = queue.pop(0) if queue else None
        if isinstance(action, BaseException):
            raise action
        if callable(action):
            action(pdf)
        raw = {"children": [{"id": "/page/0", "bbox": [0, 0, 100, 100], "children": [
            {"id": "/page/0/Text/0", "block_type": "Text", "bbox": [10, 10, 90, 30], "html": f"<p>Evidence {name}</p>"},
            {"id": "/page/0/Picture/0", "block_type": "Picture", "bbox": [10, 40, 90, 80], "html": "",
             "images": {"/page/0/Picture/0": "raw"}}]}]}
        return MarkerEvidence(raw, "", {"_page_0_Picture_0.png": png()})


@pytest.fixture
def env(tmp_path, monkeypatch):
    from pdf_converter import marker_adapter, source
    fakes = Fakes()

    def collect(pdf):
        name = Path(pdf).read_bytes().decode()
        if name.startswith("corrupt"):
            raise ValueError("PDFSyntaxError: no /Root object")
        text = "" if name.startswith("scanned") else f"Evidence {name}"
        return {"evidence_version": "source-1", "page_count": 1, "pages": [{"page_number": 1, "width": 100,
                "height": 100, "rotation": 0, "text": text, "tables": [], "image_regions": [], "words": []}]}

    monkeypatch.setattr(source, "collect_source", collect)
    monkeypatch.setattr(source, "capture_images", lambda *args: ([], []))
    monkeypatch.setattr(marker_adapter, "verify_model", lambda *args: {"revision": "fixture"})
    monkeypatch.setattr(marker_adapter, "extract", fakes.extract)
    monkeypatch.setattr(marker_adapter, "load_runtime", lambda *args: {})  # never load real native libraries
    inputs = tmp_path / "My PDFs"
    inputs.mkdir()
    fakes.inputs, fakes.root, fakes.model = inputs, tmp_path / "out", tmp_path / "model"

    def add(*names):
        for name in names:
            (inputs / name).write_bytes(Path(name).stem.encode())

    def run(fmt="json", **kwargs):
        messages = []
        result = convert_folder(inputs, ExportOptions(fmt), output_root=fakes.root, model_dir=fakes.model,
                                progress=messages.append, **kwargs)
        fakes.messages = messages
        return result

    fakes.add, fakes.run = add, run
    return fakes


def run_dir(env):
    (only,) = [p for p in env.root.iterdir() if p.is_dir()]
    return only


def by_name(manifest):
    return {d["filename"]: d for d in manifest["documents"].values()}


# ---------------------------------------------------------------- preflight

def test_preflight_is_deterministic_and_lists_problems_before_work(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    with pytest.raises(PreflightError, match="No PDF files"):
        preflight(folder)
    with pytest.raises(PreflightError, match="does not exist"):
        preflight(tmp_path / "missing")
    for name in ("b.PDF", "A.pdf", "CON.pdf", "Ünïcode name.pdf"):
        (folder / name).write_bytes(name.encode())
    (folder / "nested").mkdir()
    (folder / "nested" / "hidden.pdf").write_bytes(b"x")
    found = preflight(f'  "{folder}"  ')  # pasted quotes and spaces
    assert [d.filename for d in found["documents"]] == ["A.pdf", "b.PDF", "CON.pdf", "Ünïcode name.pdf"]
    assert found["subfolders"] == ["nested"]
    keys = [d.key for d in found["documents"]]
    assert len({k.casefold() for k in keys}) == 4
    assert all(k.isascii() and "/" not in k and not k.casefold().startswith("con.") for k in keys)
    (folder / "notes.txt").write_text("x")
    (folder / "SOURCES.md").write_text("x")
    with pytest.raises(PreflightError, match="notes.txt") as error:
        preflight(folder)
    assert "SOURCES.md" in str(error.value)
    with pytest.raises(PreflightError, match="inside the input"):
        check_output_location(folder, folder / "results")
    assert clean_path("'C:/with space/ä'") == Path("C:/with space/ä")


def test_identical_label_and_bytes_get_distinct_keys(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "a-b.pdf").write_bytes(b"same")
    (folder / "a b.pdf").write_bytes(b"same")
    keys = [d.key for d in preflight(folder)["documents"]]
    assert len(set(keys)) == 2


# ---------------------------------------------------------------- lifecycle

def test_failures_are_isolated_and_terminal_inputs_are_not_retried(env):
    env.add("good.pdf", "scanned.pdf", "corrupt.pdf", "bad.PDF")
    env.plan["bad"] = [RuntimeError("deterministic adapter bug")]
    before = {p.name: sha256(p) for p in env.inputs.iterdir()}
    manifest = env.run()
    docs = by_name(manifest)
    assert {n: d["status"] for n, d in docs.items()} == {
        "bad.PDF": "failed", "corrupt.pdf": "failed", "good.pdf": "needs_review", "scanned.pdf": "unsupported"}
    assert {n: len(d["attempts"]) for n, d in docs.items()} == {n: 1 for n in docs}
    assert sorted(env.calls) == ["bad", "good"]  # no model work for scanned/corrupt; no futile retries
    assert docs["corrupt.pdf"]["attempts"][0]["category"] == "input"
    assert docs["bad.PDF"]["attempts"][0]["category"] == "processing"
    assert {p.name: sha256(p) for p in env.inputs.iterdir()} == before
    out = run_dir(env)
    assert not (out / "outputs").exists()  # uncalibrated profile: nothing validated
    for doc in docs.values():
        package = out / doc["artifact_location"]
        assert package.parent.name == "review" and (package / "source.pdf").read_bytes() == (env.inputs / doc["filename"]).read_bytes()
        drafts = list(package.glob("document*"))
        assert [p.name for p in drafts] == (["document.UNVERIFIED.json"] if doc["status"] == "needs_review" else [])
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert report["counts"] == {"validated": 0, "needs_review": 1, "failed": 2, "unsupported": 1}
    assert sorted(d["filename"] for d in report["documents"]) == sorted(docs) and all(d["source_unchanged"] for d in report["documents"])
    assert exit_code(manifest) == 2
    for relative, digest in [(r, h) for d in docs.values() for r, h in d["artifacts"].items()]:
        assert sha256(out / relative) == digest
    assert not (out / "_work" / "stage").exists()


def test_baseline_completes_before_recovery_and_reuses_saved_extraction(env, monkeypatch):
    from pdf_converter import pipeline
    env.add("a.pdf", "b.pdf", "c.pdf")
    env.plan["a"] = [TimeoutError("worker timed out")]  # before extraction finished
    real = pipeline.validate_document
    failures = {"c": 1}

    def flaky(document, source, stage):
        name = document["source"]["filename"].removesuffix(".pdf")
        if failures.get(name):
            failures[name] -= 1
            raise PermissionError("antivirus briefly locked an asset")
        return real(document, source, stage)

    monkeypatch.setattr(pipeline, "validate_document", flaky)
    manifest = env.run()
    docs = by_name(manifest)
    assert env.calls == ["a", "b", "c", "a"]  # pass 1 over all three first; c never re-extracted
    assert [(x["pass"], x["strategy"]) for x in docs["a.pdf"]["attempts"]] == [(1, "baseline"), (2, "baseline")]
    assert [(x["pass"], x["strategy"]) for x in docs["c.pdf"]["attempts"]] == [(1, "baseline"), (2, "reuse-raw")]
    assert all(d["status"] == "needs_review" for d in docs.values())
    assert docs["b.pdf"]["attempts"][0]["pass"] == 1 and len(docs["b.pdf"]["attempts"]) == 1
    assert any("retry queued" in m for m in env.messages) and any(m.startswith("Pass 1 finished") for m in env.messages)
    out = run_dir(env)
    assert (out / docs["c.pdf"]["attempts"][1]["diagnostics"] / "reused-evidence.json").exists()
    assert (out / "_work" / "retry" / docs["a.pdf"]["key"] / "source.pdf").read_bytes() == b"a"


def test_attempts_never_exceed_three(env):
    env.add("flaky.pdf", "fine.pdf")
    env.plan["flaky"] = [OSError("transient")] * 5
    manifest = env.run("markdown")
    doc = by_name(manifest)["flaky.pdf"]
    assert len(doc["attempts"]) == 3 and env.calls.count("flaky") == 3
    assert doc["status"] == "failed" and "Attempt limit" in doc["stop_reason"]
    assert by_name(manifest)["fine.pdf"]["status"] == "needs_review"


def test_source_change_during_processing_is_not_retried(env):
    env.add("moving.pdf")
    env.plan["moving"] = [lambda pdf: Path(pdf).write_bytes(b"moving-edited")]
    manifest = env.run()
    doc = by_name(manifest)["moving.pdf"]
    assert doc["status"] == "failed" and doc["attempts"][0]["category"] == "source_changed"
    assert len(doc["attempts"]) == 1
    assert json.loads((run_dir(env) / "report.json").read_text())["documents"][0]["source_unchanged"] is False


def test_environment_failure_stops_run_without_spending_other_budgets_then_resumes(env):
    env.add("a.pdf", "b.pdf", "c.pdf")
    env.plan["b"] = [MemoryError()]
    with pytest.raises(EnvironmentFailure) as error:
        env.run()
    out = error.value.run_dir
    saved = json.loads((out / "manifest.json").read_text())
    assert saved["status"] == "stopped" and env.calls == ["a", "b"]
    assert {n: d["status"] for n, d in by_name(saved).items()} == {"a.pdf": "needs_review", "b.pdf": "retry_pending", "c.pdf": "queued"}
    assert "Run stopped" in (out / "report.md").read_text(encoding="utf-8")
    assert exit_code(saved) == 1
    manifest = resume_run(out, model_dir=env.model, progress=lambda m: None)
    assert env.calls == ["a", "b", "c", "b"]  # c's baseline before b's recovery; a skipped
    docs = by_name(manifest)
    assert [x["number"] for x in docs["b.pdf"]["attempts"]] == [1, 2]
    assert all(d["status"] == "needs_review" for d in docs.values()) and manifest["status"] == "completed"


def test_interrupt_is_durable_and_resume_counts_consumed_attempts(env):
    env.add("a.pdf", "b.pdf")
    env.plan["a"] = [KeyboardInterrupt()] * 3
    for expected_attempts in (1, 2, 3):
        with pytest.raises(KeyboardInterrupt) as error:
            if expected_attempts == 1:
                env.run()
            else:
                resume_run(out, model_dir=env.model, progress=lambda m: None)
        out = error.value.run_dir
        saved = json.loads((out / "manifest.json").read_text())
        assert saved["status"] == "interrupted" and exit_code(saved) == 130
        assert len(by_name(saved)["a.pdf"]["attempts"]) == expected_attempts
    # First resume runs b's never-started baseline before a's recovery.
    assert env.calls == ["a", "b", "a", "a"]
    manifest = resume_run(out, model_dir=env.model, progress=lambda m: None)
    docs = by_name(manifest)
    assert env.calls == ["a", "b", "a", "a"]  # budget exhausted: no fourth attempt
    assert docs["a.pdf"]["status"] == "failed" and len(docs["a.pdf"]["attempts"]) == 3
    assert docs["b.pdf"]["status"] == "needs_review"


def test_resume_quarantines_unrecorded_promotion_and_counts_the_crashed_attempt(env):
    env.add("a.pdf")
    env.plan["a"] = [KeyboardInterrupt()]
    with pytest.raises(KeyboardInterrupt) as error:
        env.run()
    out = error.value.run_dir
    manifest = json.loads((out / "manifest.json").read_text())
    doc = by_name(manifest)["a.pdf"]
    # Simulate a hard kill after promotion but before the ledger flush.
    doc["attempts"][0]["status"], doc["status"] = "processing", "processing"
    (out / "manifest.json").write_text(json.dumps(manifest))
    orphan = out / "outputs" / doc["key"]
    orphan.mkdir(parents=True)
    (orphan / "document.json").write_text("{}")
    resumed = resume_run(out, model_dir=env.model, progress=lambda m: None)
    doc = by_name(resumed)["a.pdf"]
    assert doc["attempts"][0]["status"] == "interrupted" and len(doc["attempts"]) == 2
    assert not (out / "outputs").exists() or not any((out / "outputs").iterdir())
    assert list((out / "diagnostics" / doc["key"]).glob("unrecorded-outputs-*/document.json"))


def test_resume_refuses_changed_inputs_tampered_artifacts_and_finished_runs_stay_put(env):
    env.add("a.pdf")
    manifest = env.run()
    out = run_dir(env)
    again = resume_run(out, model_dir=env.model, progress=lambda m: None)
    assert env.calls == ["a"] and again["status"] == "completed"  # nothing redone
    doc = by_name(manifest)["a.pdf"]
    draft = out / doc["artifact_location"] / "document.UNVERIFIED.json"
    original = draft.read_bytes()
    draft.write_bytes(original + b" ")
    with pytest.raises(RunIdentityError, match="changed"):
        resume_run(out, model_dir=env.model)
    draft.write_bytes(original)
    env.add("new.pdf")
    with pytest.raises(RunIdentityError, match="Input PDFs changed"):
        resume_run(out, model_dir=env.model)
    (env.inputs / "new.pdf").unlink()
    saved = json.loads((out / "manifest.json").read_text())
    saved["identity"]["fingerprint"] = "0" * 64
    (out / "manifest.json").write_text(json.dumps(saved))
    with pytest.raises(RunIdentityError, match="Start a fresh run"):
        resume_run(out, model_dir=env.model)


@pytest.mark.parametrize("fmt", ["json", "markdown"])
def test_validated_documents_are_routed_to_outputs_without_unverified_names(env, monkeypatch, fmt):
    from pdf_converter import pipeline
    # Stand-in for a future calibrated profile; the real profile never validates.
    monkeypatch.setattr(pipeline, "decide_status", lambda findings, profile=None: "validated")
    env.add("a.pdf")
    manifest = env.run(fmt)
    doc = by_name(manifest)["a.pdf"]
    package = run_dir(env) / doc["artifact_location"]
    extension = "json" if fmt == "json" else "md"
    assert doc["status"] == "validated" and package.parent.name == "outputs"
    assert (package / f"document.{extension}").is_file() and not (package / "source.pdf").exists()
    assert not list(package.glob("*UNVERIFIED*")) and (package / "assets" / "_page_0_Picture_0.png").is_file()
    if fmt == "json":
        assert json.loads((package / "document.json").read_text(encoding="utf-8"))["quality"]["status"] == "validated"
    assert exit_code(manifest) == 0


def test_real_profile_never_validates():
    from pdf_converter.pipeline import decide_status
    assert decide_status([]) == "needs_review"
    assert decide_status([], {"calibrated": True}) == "validated"
    assert decide_status([{"severity": "blocking"}], {"calibrated": True}) == "needs_review"


# ---------------------------------------------------------------- archive

def test_archive_is_portable_separated_and_excludes_work(env, tmp_path):
    env.add("a.pdf", "corrupt.pdf")
    env.run("markdown")
    out = run_dir(env)
    (out / "_work" / "secret.txt").parent.mkdir(exist_ok=True)
    (out / "_work" / "secret.txt").write_text("x")
    archive = create_archive(out, tmp_path / "downloads")
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        assert z.testzip() is None
        z.extractall(tmp_path / "unzipped")
    assert not any("/_work/" in n for n in names)
    assert any(n.endswith("document.UNVERIFIED.md") and "/review/" in n for n in names)
    assert not any("/outputs/" in n for n in names)
    root = tmp_path / "unzipped" / out.name
    draft = next(root.glob("review/*/document.UNVERIFIED.md"))
    assert "](assets/" in draft.read_text(encoding="utf-8") or 'src="assets/' in draft.read_text(encoding="utf-8")
    assert (root / "report.md").is_file() and (root / "manifest.json").is_file()


def test_broken_links_detected():
    files = {"review/k/document.UNVERIFIED.md": b"![](assets/x.png) <img src=\"assets/y.png\">",
             "review/k/assets/x.png": b"", "outputs/j/document.json": json.dumps({"assets": [{"path": "../escape.png"}]}).encode()}
    assert broken_links(files) == ["review/k/document.UNVERIFIED.md -> assets/y.png", "outputs/j/document.json -> ../escape.png"]


# ---------------------------------------------------------------- CLI

class Stdin(io.StringIO):
    def __init__(self, tty):
        super().__init__()
        self.tty = tty

    def isatty(self):
        return self.tty


def test_cli_non_interactive_never_prompts_and_reports(env, monkeypatch):
    from pdf_converter.__main__ import main
    monkeypatch.setattr("builtins.input", lambda *a: pytest.fail("prompted"))
    out = io.StringIO()
    assert main(["--input", str(env.inputs)], stdin=Stdin(False), out=out) == 1
    assert "Missing --format" in out.getvalue()
    out = io.StringIO()
    assert main(["--input", str(env.inputs), "--format", "json", "--model-dir", str(env.model)], stdin=Stdin(False), out=out) == 1
    assert "No PDF files" in out.getvalue()
    env.add("a.pdf")
    out = io.StringIO()
    code = main(["--input", f'"{env.inputs}"', "--format", "markdown", "--output-root", str(env.root),
                 "--model-dir", str(env.model), "--zip"], stdin=Stdin(False), out=out)
    text = out.getvalue()
    assert code == 2
    assert "1 PDFs processed: 0 validated, 1 needs review" in text and "not a manual accuracy guarantee" in text
    assert "Review: a.pdf - needs_review" in text and "ZIP:" in text and "Starting pass 1" in text
    out = io.StringIO()
    assert main(["--resume", str(run_dir(env)), "--format", "json"], stdin=Stdin(False), out=out) == 1


def test_cli_interactive_prompts_only_for_missing_values(env, monkeypatch):
    from pdf_converter.__main__ import main
    env.add("a.pdf")
    answers = iter([str(env.root / "nowhere"), f"'{env.inputs}'", "3", "2"])
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or next(answers))
    out = io.StringIO()
    code = main(["--output-root", str(env.root), "--model-dir", str(env.model)], stdin=Stdin(True), out=out)
    assert code == 2
    assert prompts == ["Input folder: ", "Input folder: ", "Output format: 1 Markdown / 2 JSON: ", "Output format: 1 Markdown / 2 JSON: "]
    assert "does not exist" in out.getvalue()
    assert list(run_dir(env).glob("review/*/document.UNVERIFIED.json"))


def test_cli_missing_model_is_actionable_run_failure(tmp_path):
    from pdf_converter.__main__ import main
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "a.pdf").write_bytes(b"a")
    out = io.StringIO()
    assert main(["--input", str(folder), "--format", "json", "--model-dir", str(tmp_path / "none")], stdin=Stdin(False), out=out) == 1
    assert "--download-models" in out.getvalue()
    assert not (tmp_path / "in_converted").exists() or not any((tmp_path / "in_converted").iterdir())


def test_concurrent_use_of_a_run_is_refused(env):
    import os
    import socket
    env.add("a.pdf")
    env.run()
    out = run_dir(env)
    assert not (out / "run.lock").exists()
    (out / "run.lock").write_text(json.dumps({"pid": os.getpid(), "host": socket.gethostname()}))
    with pytest.raises(RunIdentityError, match="delete run.lock"):
        resume_run(out, model_dir=env.model)
    (out / "run.lock").unlink()
    assert resume_run(out, model_dir=env.model, progress=lambda m: None)["status"] == "completed"


def test_unloadable_runtime_stops_before_any_document_attempt(env, monkeypatch):
    from pdf_converter import marker_adapter
    env.add("a.pdf", "b.pdf")

    def blocked(model_dir):
        raise ImportError("DLL load failed while importing _native: An Application Control policy has blocked this file.")

    monkeypatch.setattr(marker_adapter, "load_runtime", blocked)
    with pytest.raises(EnvironmentFailure, match="could not start"):
        env.run()
    assert env.calls == [] and not env.root.exists()


def test_windows_native_library_errors_are_environment_not_transient():
    from pdf_converter.batch import classify

    class PolicyBlocked(OSError):
        winerror = 4551  # "An Application Control policy has blocked this file"

    assert classify(PolicyBlocked("blocked torch_python.dll"), "extraction") == "environment"
    assert classify(PermissionError("locked"), "processing") == "transient"


def test_locked_source_read_is_transient_and_setup_errors_do_not_crash(env, monkeypatch):
    from pdf_converter import source
    from pdf_converter.batch import BatchRun, classify
    assert classify(PermissionError("locked by antivirus"), "source") == "transient"
    assert classify(ValueError("PDFSyntaxError"), "source") == "input"
    env.add("a.pdf", "b.pdf")
    real = source.collect_source
    locks = {"a": 1}

    def locked_once(pdf):
        name = Path(pdf).read_bytes().decode()
        if locks.get(name):
            locks[name] -= 1
            raise PermissionError("locked by antivirus")
        return real(pdf)

    monkeypatch.setattr(source, "collect_source", locked_once)
    original = BatchRun.input_path
    broken = {"b": 1}

    def flaky_path(self, document):
        if broken.get(document["filename"][0]):
            broken[document["filename"][0]] -= 1
            raise OSError("share temporarily unavailable")
        return original(self, document)

    monkeypatch.setattr(BatchRun, "input_path", flaky_path)
    docs = by_name(env.run())
    assert [a["category"] for a in docs["a.pdf"]["attempts"]] == ["transient", None]
    assert [a["category"] for a in docs["b.pdf"]["attempts"]] == ["transient", None]
    assert docs["a.pdf"]["status"] == docs["b.pdf"]["status"] == "needs_review"
