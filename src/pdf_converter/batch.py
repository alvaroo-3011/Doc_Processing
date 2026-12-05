"""M3 batch service: baseline pass over every document, then bounded recovery.

`convert_folder` and `resume_run` are the one callable core for the CLI and the
notebook. The JSON manifest is the ledger; reports are recomputed from it.

Recovery is evidence-based. A retry happens only when a recorded cause justifies
it (transient I/O or interruption), preferring saved raw extraction over another
model run. needs_review findings have no tested repair strategy under the
uncalibrated profile, so they stop after attempt 1 with the reason recorded.
"""

from collections import Counter
from datetime import datetime, timezone
import errno
import hashlib
import importlib.metadata
import json
import os
import socket
from pathlib import Path
import platform
import shutil
import time
import traceback
import uuid

from . import __version__
from .config import ExportOptions, implementation_identity, profile_identity
from .discovery import PreflightError, check_output_location, preflight
from .pipeline import ExportFidelityError, build_package, load_raw_evidence
from .storage import atomic_bytes, atomic_json, sha256

MANIFEST_VERSION = "batch-1"
MAX_ATTEMPTS = 3
TERMINAL = ("validated", "needs_review", "failed", "unsupported")


class EnvironmentFailure(RuntimeError):
    """A run-level problem (dependency, model, memory, disk). Stops the run."""


class MissingEvidence(LookupError):
    """Cached-evidence mode has nothing for this source."""


class RunIdentityError(RuntimeError):
    """Resume refused: the run is not intact or its identity changed."""


def now():
    return datetime.now(timezone.utc).isoformat()


class RunLock:
    """One process per run folder. A stale lock is cleared only when provably dead."""

    def __init__(self, run_dir: Path):
        self.path = run_dir / "run.lock"

    def __enter__(self):
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._stale():
                    raise RunIdentityError(f"Another conversion appears to be using this run ({self.path}). "
                                           "If no conversion is running, delete run.lock and resume again.")
                self.path.unlink(missing_ok=True)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump({"pid": os.getpid(), "host": socket.gethostname(), "started_at": now()}, stream)
            return self
        raise RunIdentityError(f"Could not acquire {self.path}")

    def _stale(self) -> bool:
        try:
            owner = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        if owner.get("host") != socket.gethostname() or os.name == "nt":
            return False  # cannot prove the owner is gone (Windows signal 0 is not a probe)
        try:
            os.kill(owner["pid"], 0)
        except ProcessLookupError:
            return True
        except (PermissionError, KeyError, TypeError):
            return False
        return False

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)


def _fingerprint(data) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------- extraction

class LiveExtraction:
    """Pinned local Marker profile. Models load once and are reused per document."""

    mode = "live"

    def __init__(self, model_dir):
        self.model_dir = Path(model_dir).resolve()

    def identity(self):
        from .marker_adapter import MARKER_CONFIG, MODEL_REPO, MODEL_REVISION
        return {"mode": "live", "marker_config": MARKER_CONFIG, "model": {"repo": MODEL_REPO, "revision": MODEL_REVISION}}

    def check(self):
        from .marker_adapter import verify_model
        try:
            self.model = verify_model(self.model_dir)
        except (OSError, ValueError, KeyError) as error:
            raise EnvironmentFailure(f"Layout model/font is missing or changed in {self.model_dir}: {error}. "
                                     "Run model setup (--download-models) before converting.") from error
        from .marker_adapter import load_runtime
        try:
            # Import native libraries and load models once, before any document
            # attempt: a DLL/policy block or model-load failure is run-level,
            # not a per-document transient, and must not consume attempts.
            load_runtime(self.model_dir)
        except Exception as error:
            raise EnvironmentFailure(f"The conversion runtime could not start ({type(error).__name__}: {error}).") from error

    def __call__(self, pdf, digest, attempt_dir):
        from .marker_adapter import MARKER_CONFIG, extract
        extracted = extract(pdf, self.model_dir)
        return extracted.raw, extracted.images, {"config": MARKER_CONFIG, "model": self.model, "evidence_origin": "live extraction"}


class CachedExtraction:
    """Explicit regression mode: reuse earlier single/M0 raw evidence bound to source hashes."""

    mode = "cached"

    def __init__(self, evidence_dirs):
        self.by_hash = {}
        for directory in evidence_dirs:
            directory = Path(directory).resolve()
            manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
            digest = manifest["source"]["sha256"]
            if digest in self.by_hash:
                raise ValueError(f"Two evidence directories describe the same source: {digest[:12]}")
            self.by_hash[digest] = directory

    def identity(self):
        return {"mode": "cached", "evidence": {d: sha256(p / "manifest.json") for d, p in sorted(self.by_hash.items())}}

    def check(self):
        pass

    def __call__(self, pdf, digest, attempt_dir):
        from .single import _cached_evidence
        if digest not in self.by_hash:
            raise MissingEvidence("No cached extraction evidence was supplied for this source")
        raw, payloads, metadata, read_files = _cached_evidence(self.by_hash[digest], pdf, digest)
        atomic_json(attempt_dir / "cache-inputs.json", {"files": read_files, "limitation": "Hashes record reused bytes, not authenticity or source accuracy"})
        return raw, payloads, {**metadata, "evidence_origin": "cached extraction; source evidence freshly collected"}


# ---------------------------------------------------------------- classification

def classify(error: BaseException, stage: str) -> str:
    """Map an attempt error to a recovery category (see architecture.md §6)."""
    if isinstance(error, (MemoryError, ImportError, EnvironmentFailure)):
        return "environment"
    if isinstance(error, OSError) and error.errno in {errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)}:
        return "environment"
    # Windows native-library failures: module not found, bad image, DLL init
    # failed, Application Control block. Retrying a document cannot fix these.
    if isinstance(error, OSError) and getattr(error, "winerror", None) in {126, 193, 1114, 4551}:
        return "environment"
    if isinstance(error, (OSError, TimeoutError)):
        return "transient"  # e.g. a file briefly locked by antivirus or sync software
    if stage == "source":
        return "input"  # corrupt/encrypted/malformed bytes do not change between attempts
    if isinstance(error, MissingEvidence):
        return "no_evidence"
    if isinstance(error, ExportFidelityError):
        return "export"
    return "processing"


# "environment" is reached only through resume: the run stopped instead of
# spending every document's budget, and the user fixed the environment.
RETRYABLE = {"transient", "interrupted", "environment"}
STOP_REASONS = {
    "input": "The PDF could not be read (corrupt, encrypted or malformed). Retrying the same bytes cannot help.",
    "no_evidence": "No extraction source is available for this document in cached-evidence mode.",
    "export": "The saved export failed its own fidelity checks. No tested alternative export strategy exists.",
    "processing": "A deterministic processing error occurred. Repeating the same strategy would fail identically; diagnostics retained.",
    "needs_review": "Automatic checks left blocking findings or the profile is uncalibrated. No tested recovery strategy addresses them yet, so the draft was not reprocessed.",
    "source_changed": "The original PDF changed during processing. Start a fresh run with stable inputs.",
}


def next_strategy(document: dict, diagnostics_root: Path):
    """Return (strategy, justification) for the next attempt, or (None, reason)."""
    attempts = document["attempts"]
    if len(attempts) >= MAX_ATTEMPTS:
        return None, f"Attempt limit reached ({MAX_ATTEMPTS} per document per run, including resume)."
    last = attempts[-1]
    category = last.get("category")
    if category not in RETRYABLE:
        return None, STOP_REASONS.get(category, "No justified recovery strategy remains.")
    raw_dir = diagnostics_root / last["diagnostics"].split("/", 1)[1]
    if all((raw_dir / name).is_file() for name in ("marker.raw.json", "processing.json", "marker-images.json")):
        return "reuse-raw", f"Attempt {last['number']} ended by {category} after extraction; re-normalize its saved raw evidence without rerunning models."
    return "baseline", f"Attempt {last['number']} ended by {category} before extraction completed; repeat the baseline once for this documented non-deterministic cause."


# ---------------------------------------------------------------- run

class BatchRun:
    def __init__(self, run_dir: Path, manifest: dict, extraction, progress):
        self.run_dir, self.manifest, self.extraction, self.progress = run_dir, manifest, extraction, progress

    # ledger helpers
    def flush(self):
        atomic_json(self.run_dir / "manifest.json", self.manifest)

    def documents(self):
        return list(self.manifest["documents"].values())

    def _label(self, document):
        keys = list(self.manifest["documents"])
        return f"[{keys.index(document['key']) + 1}/{len(keys)}] {document['filename']}"

    def _inventory(self, document):
        files = {}
        for root in (document.get("artifact_location"), "diagnostics/" + document["key"]):
            if root and (self.run_dir / root).is_dir():
                for path in sorted((self.run_dir / root).rglob("*")):
                    if path.is_file():
                        files[path.relative_to(self.run_dir).as_posix()] = sha256(path)
        document["artifacts"] = files

    def _promote(self, stage: Path, area: str, key: str) -> str:
        target = self.run_dir / area / key
        if target.exists():
            raise FileExistsError(f"Refusing to replace an existing package: {area}/{key}")
        target.parent.mkdir(parents=True, exist_ok=True)
        stage.rename(target)
        return f"{area}/{key}"

    def _review_package(self, document, pdf: Path, status: str, issues: dict) -> None:
        stage = self.run_dir / "_work" / "stage" / document["key"] / "terminal"
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir(parents=True)
        try:
            shutil.copyfile(pdf, stage / "source.pdf")
        except OSError as error:
            issues["source_copy_error"] = str(error)
        atomic_json(stage / "issues.json", {"status": status, **issues})
        document["artifact_location"] = self._promote(stage, "review", document["key"])

    # attempts
    def run_attempt(self, document: dict, pass_number: int, strategy: str, justification: str) -> None:
        key, number = document["key"], len(document["attempts"]) + 1
        relative = f"diagnostics/{key}/attempt-{number:02}"
        attempt_dir = self.run_dir / relative
        stage = self.run_dir / "_work" / "stage" / key / f"attempt-{number:02}"
        record = {"number": number, "pass": pass_number, "strategy": strategy, "justification": justification,
                  "status": "processing", "category": None, "started_at": now(), "diagnostics": relative}
        document["attempts"].append(record)
        document["status"] = "processing"
        self.flush()  # durable before any work: a crash still consumes this attempt
        self.progress(f"{self._label(document)} - attempt {number}/{MAX_ATTEMPTS} - {strategy}")
        started, stage_name = time.perf_counter(), "setup"
        pdf = self.original_path(document)
        try:
            pdf = self.input_path(document)
            attempt_dir.mkdir(parents=True, exist_ok=False)
            if stage.exists():
                shutil.rmtree(stage)
            stage.mkdir(parents=True)
            stage_name = "source"
            if sha256(pdf) != document["sha256"]:
                record["category"] = "source_changed"
                raise ValueError("Source PDF bytes differ from the preflight checksum")
            from . import source as source_module
            source = source_module.collect_source(pdf)
            if not source["pages"]:
                raise ValueError("PDF contains no pages")
            atomic_json(attempt_dir / "source-evidence.json", source)
            document["page_count"] = source["page_count"]
            stage_name = "extraction"
            if not any(p["text"].strip() for p in source["pages"]):
                reason = "Scanned-only/no selectable text; OCR is outside scope. No model work performed."
                record.update(status="unsupported")
                document.update(status="unsupported", stop_reason=reason)
                self._review_package(document, pdf, "unsupported", {"reason": reason})
                return
            identity_source = {"filename": document["filename"], "sha256": document["sha256"], "page_count": source["page_count"]}
            if strategy == "reuse-raw":
                previous = self.run_dir / document["attempts"][-2]["diagnostics"]
                extraction = lambda: load_raw_evidence(previous)
                atomic_json(attempt_dir / "reused-evidence.json", {"from": document["attempts"][-2]["diagnostics"]})
            else:
                extraction = lambda: self.extraction(pdf, document["sha256"], attempt_dir)
            stage_name = "processing"
            built = build_package(pdf, source, identity_source, self.options, stage=stage, attempt_dir=attempt_dir,
                                  extraction=extraction, keep_payloads=True, capture=source_module.capture_images,
                                  environment_reference="../../diagnostics/run-environment.json")
            if built["selected"]["processing"]["implementation_sha256"] != self.manifest["identity"]["implementation_sha256"]:
                raise RuntimeError("Core files changed during the run; refusing an inconsistent implementation identity")
            findings = built["selected"]["quality"]["findings"]
            document["finding_counts"] = dict(Counter(f["code"] for f in findings))
            document["flagged_pages"] = sorted({f["page_number"] for f in findings if f["severity"] == "blocking" and f["page_number"]})
            if sha256(pdf) != document["sha256"]:
                record["category"] = "source_changed"
                raise ValueError("Source PDF bytes changed during processing")
            status = built["status"]
            if status == "validated":
                document["artifact_location"] = self._promote(stage, "outputs", key)
                document.update(status="validated", stop_reason=None)
            else:
                atomic_json(stage / "issues.json", {"status": "needs_review", "findings": findings,
                    "flagged_pages": document["flagged_pages"],
                    "suggested_checks": "Compare flagged PDF pages, especially tables, against the source before use."})
                shutil.copyfile(pdf, stage / "source.pdf")
                document["artifact_location"] = self._promote(stage, "review", key)
                document.update(status="needs_review", stop_reason=STOP_REASONS["needs_review"])
            record["status"] = status
        except (KeyboardInterrupt, SystemExit):
            record.update(status="interrupted", category="interrupted")
            document["status"] = "interrupted"
            self._write_error(attempt_dir)
            raise
        except BaseException as error:
            record["category"] = record["category"] or classify(error, stage_name)
            record.update(status="error", error={"type": type(error).__name__, "message": str(error)})
            self._write_error(attempt_dir)
            self.progress(f"{self._label(document)} - attempt {number} error ({record['category']}): {error}")
            if record["category"] == "environment":
                document["status"] = "retry_pending"
                raise EnvironmentFailure(f"{type(error).__name__}: {error}") from error
            self._settle_after_error(document, pdf)
        finally:
            record["finished_at"] = now()
            record["elapsed_seconds"] = round(time.perf_counter() - started, 3)
            self._inventory(document)
            self.flush()

    def _write_error(self, attempt_dir):
        try:
            atomic_bytes(attempt_dir / "error.txt", traceback.format_exc().encode("utf-8"))
        except OSError:
            pass

    def _settle_after_error(self, document, pdf):
        strategy, reason = next_strategy(document, self.run_dir / "diagnostics")
        if strategy:
            retry = self.run_dir / "_work" / "retry" / document["key"] / "source.pdf"
            retry.parent.mkdir(parents=True, exist_ok=True)
            if not retry.exists():
                shutil.copyfile(self.original_path(document), retry)
            document["status"] = "retry_pending"
            self.progress(f"{self._label(document)} - retry queued: {reason}")
        else:
            self._fail(document, pdf, reason)

    def _fail(self, document, pdf, reason):
        last = document["attempts"][-1] if document["attempts"] else {}
        document.update(status="failed", stop_reason=reason)
        self._review_package(document, pdf, "failed", {"reason": reason, "attempts": document["attempts"],
                             "last_error": last.get("error")})

    def original_path(self, document):
        return Path(self.manifest["input"]["folder"]) / document["filename"]

    def input_path(self, document):
        """Recovery attempts read the separated working copy; originals stay untouched."""
        retry = self.run_dir / "_work" / "retry" / document["key"] / "source.pdf"
        return retry if retry.is_file() and sha256(retry) == document["sha256"] else self.original_path(document)

    # passes
    def execute(self) -> dict:
        with RunLock(self.run_dir):
            return self._execute()

    def _execute(self) -> dict:
        self.options = ExportOptions(**self.manifest["options"])
        self.manifest["status"] = "processing"
        self.manifest.setdefault("runs", []).append({"started_at": now(), "app_version": __version__})
        self.flush()
        try:
            baseline = [d for d in self.documents() if not d["attempts"] and d["status"] == "queued"]
            if baseline:
                self.progress(f"Starting pass 1 of up to {MAX_ATTEMPTS}: {len(baseline)} document(s).")
                for document in baseline:
                    self.run_attempt(document, 1, "baseline", "First pass over every eligible document.")
                self._pass_summary(1)
            for pass_number in range(2, MAX_ATTEMPTS + 1):
                pending = [d for d in self.documents() if d["status"] in ("retry_pending", "interrupted")]
                if not pending:
                    break
                self.progress(f"Starting recovery pass {pass_number}: {len(pending)} document(s).")
                for document in pending:
                    strategy, reason = next_strategy(document, self.run_dir / "diagnostics")
                    if strategy is None:
                        self._fail(document, self.input_path(document), reason)
                        self._inventory(document)
                        self.flush()
                        continue
                    self.run_attempt(document, pass_number, strategy, reason)
                self._pass_summary(pass_number)
            for document in self.documents():  # budget spent while still pending
                if document["status"] not in TERMINAL:
                    _, reason = next_strategy(document, self.run_dir / "diagnostics")
                    self._fail(document, self.input_path(document), reason)
                    self._inventory(document)
            self.manifest["status"] = "completed"
        except (KeyboardInterrupt, SystemExit) as error:
            self.manifest["status"] = "interrupted"
            error.run_dir = self.run_dir
            raise
        except EnvironmentFailure as error:
            error.run_dir = self.run_dir
            self.manifest["status"] = "stopped"
            self.manifest["run_error"] = {"type": "EnvironmentFailure", "message": str(error)}
            raise
        finally:
            self.manifest["runs"][-1]["finished_at"] = now()
            self.manifest["source_hashes_after"] = {
                d["key"]: (sha256(self.original_path(d)) if self.original_path(d).is_file() else None)
                for d in self.documents()}
            shutil.rmtree(self.run_dir / "_work" / "stage", ignore_errors=True)
            self.flush()
            from .reporting import write_reports
            write_reports(self.run_dir)
        return self.manifest

    def _pass_summary(self, number):
        counts = Counter(d["status"] for d in self.documents())
        queued = counts.get("retry_pending", 0) + counts.get("interrupted", 0)
        parts = [f"{counts[s]} {s}" for s in TERMINAL if counts.get(s)]
        self.progress(f"Pass {number} finished: {', '.join(parts) or 'no terminal outcomes'}; {queued} queued for recovery.")


def _environment():
    return {"python": platform.python_version(), "platform": platform.platform(),
            "packages": {d.metadata["Name"]: d.version for d in importlib.metadata.distributions()}}


def _identity(options: ExportOptions, extraction) -> dict:
    data = {"app_version": __version__, "implementation_sha256": implementation_identity()["sha256"],
            "profile_sha256": profile_identity()["sha256"], "options": vars(options),
            "extraction": extraction.identity()}
    return {**data, "fingerprint": _fingerprint(data)}


def _extraction(model_dir, evidence_dirs):
    if (model_dir is None) == (not evidence_dirs):
        raise ValueError("Supply model_dir for live extraction or evidence_dirs for cached regression, not both")
    return LiveExtraction(model_dir) if model_dir is not None else CachedExtraction(evidence_dirs)


def default_output_root(folder: Path) -> Path:
    return folder.parent / f"{folder.name}_converted"


def convert_folder(input_dir, options: ExportOptions = ExportOptions(), *, output_root=None,
                   model_dir=None, evidence_dirs=None, progress=print) -> dict:
    """Fresh run over a folder's direct PDFs. Returns the final manifest."""
    found = preflight(input_dir)
    folder, documents = found["folder"], found["documents"]
    output_root = Path(output_root).expanduser().resolve() if output_root else default_output_root(folder)
    check_output_location(folder, output_root)
    extraction = _extraction(model_dir, evidence_dirs)
    extraction.check()  # model/font identity before creating anything
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:4]
    output_root.mkdir(parents=True, exist_ok=True)
    run_dir = output_root / run_id
    run_dir.mkdir(exist_ok=False)
    manifest = {"manifest_version": MANIFEST_VERSION, "run_id": run_id, "created_at": now(),
                "input": {"folder": str(folder), "subfolders_not_scanned": found["subfolders"]},
                "options": vars(options), "identity": _identity(options, extraction), "profile": profile_identity(),
                "max_attempts": MAX_ATTEMPTS, "status": "queued",
                "documents": {d.key: {"key": d.key, "filename": d.filename, "sha256": d.sha256, "size": d.size,
                              "page_count": None, "status": "queued", "attempts": [], "artifact_location": None,
                              "artifacts": {}, "stop_reason": None, "finding_counts": {}, "flagged_pages": []}
                              for d in documents},
                "limitations": ["validated means configured automatic checks passed; it is not manual verification",
                                "Profile preservation-experimental-1 is uncalibrated: usable drafts are needs_review",
                                "Recovery retries only transient/interrupted attempts; no tested table-repair strategy yet"]}
    atomic_json(run_dir / "diagnostics" / "run-environment.json", _environment())
    atomic_json(run_dir / "manifest.json", manifest)
    progress(f"Found {len(documents)} PDF(s). Footnotes: {'included' if options.include_footnotes else 'excluded'}. "
             f"References: {'included' if options.include_references else 'excluded'}.")
    if found["subfolders"]:
        progress("Not scanned (subfolders): " + ", ".join(found["subfolders"]))
    progress(f"Results: {run_dir}")
    return BatchRun(run_dir, manifest, extraction, progress).execute()


def resume_run(run_dir, *, model_dir=None, evidence_dirs=None, progress=print) -> dict:
    """Continue an intact run with unchanged inputs/configuration/profile/code."""
    run_dir = Path(run_dir).expanduser().resolve()
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.is_file():
        raise RunIdentityError(f"No run manifest found in {run_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("manifest_version") != MANIFEST_VERSION:
        raise RunIdentityError("This folder is not a batch run created by this tool")
    options = ExportOptions(**manifest["options"])
    extraction = _extraction(model_dir, evidence_dirs)
    current = _identity(options, extraction)
    if current["fingerprint"] != manifest["identity"]["fingerprint"]:
        changed = sorted(k for k in current if k != "fingerprint" and current[k] != manifest["identity"].get(k))
        raise RunIdentityError("Configuration, code, profile or extraction identity changed (" + ", ".join(changed)
                               + "). Start a fresh run; exhausted documents are not silently reset.")
    found = preflight(manifest["input"]["folder"])
    now_inputs = {(d.key, d.filename, d.sha256) for d in found["documents"]}
    saved_inputs = {(d["key"], d["filename"], d["sha256"]) for d in manifest["documents"].values()}
    if now_inputs != saved_inputs:
        raise RunIdentityError("Input PDFs changed since this run started. Start a fresh run.")
    for document in manifest["documents"].values():
        for relative, digest in document.get("artifacts", {}).items():
            target = (run_dir / relative).resolve()
            if not target.is_relative_to(run_dir) or not target.is_file() or sha256(target) != digest:
                raise RunIdentityError(f"Recorded artifact missing or changed: {relative}. The run is not intact.")
    extraction.check()
    # Unfinished attempts were consumed. Unrecorded packages are quarantined, never trusted.
    lock = run_dir / "run.lock"
    if lock.exists() and not RunLock(run_dir)._stale():
        raise RunIdentityError(f"Another conversion appears to be using this run ({lock}). "
                               "If no conversion is running, delete run.lock and resume again.")
    for document in manifest["documents"].values():
        if document["status"] in TERMINAL:
            continue
        if document["attempts"] and document["attempts"][-1]["status"] == "processing":
            document["attempts"][-1].update(status="interrupted", category="interrupted",
                                            note="Found unfinished at resume; counted toward the attempt limit.")
            document["status"] = "interrupted"
        for area in ("outputs", "review"):
            orphan = run_dir / area / document["key"]
            if orphan.exists():
                quarantine = run_dir / "diagnostics" / document["key"] / f"unrecorded-{area}-{uuid.uuid4().hex[:6]}"
                quarantine.parent.mkdir(parents=True, exist_ok=True)
                orphan.rename(quarantine)
                document["artifact_location"] = None
    progress(f"Resuming {run_dir}")
    return BatchRun(run_dir, manifest, extraction, progress).execute()


def exit_code(manifest: dict) -> int:
    """0 all validated; 1 run/input/environment failure; 2 some not validated; 130 interrupted."""
    if manifest.get("status") == "interrupted":
        return 130
    if manifest.get("status") != "completed":
        return 1
    return 0 if all(d["status"] == "validated" for d in manifest["documents"].values()) else 2


__all__ = ["convert_folder", "resume_run", "exit_code", "PreflightError", "EnvironmentFailure", "RunIdentityError"]
