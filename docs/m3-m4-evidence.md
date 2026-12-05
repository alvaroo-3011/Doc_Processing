# M3/M4 checkpoint — batch, recovery, resume, CLI and batch notebook (0.2.0)

Session date: 2026-12-05. Platform: Windows 11, Python 3.12.10 (`.venv`), the
pinned 100-package environment (unchanged pins). Experimental; no release claim.

## What was built

| Area | Files | Contract |
| --- | --- | --- |
| Shared attempt step | `src/pdf_converter/pipeline.py` | One extraction → normalization → validation → staged export. `single.py` and `batch.py` both call it. Routing decision `decide_status`: `validated` only with a calibrated profile and zero blocking findings. |
| Preflight | `src/pdf_converter/discovery.py` | Direct files only; non-PDF files stop the run with a list; subfolders reported; uppercase `.PDF`; quoted/Unicode paths; keys `<ascii-label>-<sha12>` (collision-safe, never reserved names). Output inside input rejected. |
| Batch service | `src/pdf_converter/batch.py` | `convert_folder`, `resume_run`, `exit_code`. Manifest `batch-1`; attempt recorded durably before work; baseline pass over all documents before recovery; ≤3 attempts incl. resume; error classification; staged packages promoted by rename; run lock. |
| Reports/ZIP | `src/pdf_converter/reporting.py` | `report.md`/`report.json` recomputed from the manifest; one ZIP of manifest/reports/outputs/review/diagnostics, excluding `_work`, with CRC, index and relative-link checks. |
| CLI | `src/pdf_converter/__main__.py` | `python -m pdf_converter`; prompts only for missing values on a TTY; exit codes 0/1/2/130. |
| Model reuse | `src/pdf_converter/marker_adapter.py` | Model dict loaded once per process (Marker 2.0.0's own `scripts/convert.py` reuses one dict across files). |
| Notebook | `notebooks/convert_pdfs_colab.ipynb` | Six steps; private worker setup reused from the single-PDF notebook; multi-PDF upload; convert = fresh run or resume of the same run; interrupt forwards SIGINT and waits; download via `pdf_converter.reporting zip`. |
| Bundle | `scripts/build_colab_batch_bundle.py` | `dist/pdf-converter-colab-0.2.0.zip` (wheel, lock, notebook, START_HERE). |

## Recovery policy (as implemented)

| Attempt outcome | Category | Next step |
| --- | --- | --- |
| Usable draft with blocking findings / uncalibrated profile | — | Terminal `needs_review`. No tested repair strategy exists, so no reprocessing. |
| No selectable text | — | Terminal `unsupported`, no model work. |
| Source unreadable (corrupt/encrypted) | `input` | Terminal `failed`. |
| Source bytes changed | `source_changed` | Terminal `failed`. |
| Export failed its own fidelity checks | `export` | Terminal `failed` (no alternative export strategy). |
| Other deterministic exception | `processing` | Terminal `failed`. |
| `OSError`/`TimeoutError` (not disk-full) | `transient` | Retry: `reuse-raw` if the attempt's raw extraction was saved, else `baseline`. |
| Interrupted / unfinished at resume | `interrupted` | Same as transient; attempt counted. |
| Memory, import, model/font identity, disk full | `environment` | Run stops (`status: stopped`, exit 1); resume retries after the fix. |

Recovery reads a separated copy in `_work/retry/<key>/source.pdf`; originals are
never moved. Table-targeted recovery strategies (crop/settings) are deliberately
absent until M5 calibration provides evidence that they help.

## Checks actually run

All from the project root (Git Bash), Windows 11, `.venv` Python 3.12.10.
`TMP`/`TEMP` pointed at `artifacts/tmp` for builds/runs (sandbox temp policy).

```bash
PYTHONPATH=src .venv/Scripts/python.exe -m pytest tests/unit -q --basetemp artifacts/checks/pytest-m4-06
.venv/Scripts/python.exe -m build --wheel --no-isolation --outdir dist
uv --cache-dir .uv-cache pip install --python .venv/Scripts/python.exe --no-deps --reinstall dist/guidance_pdf_converter-0.2.0-py3-none-any.whl
.venv/Scripts/python.exe -m pytest tests/unit -q --basetemp artifacts/checks/pytest-m4-installed-02
.venv/Scripts/python.exe scripts/check_m1_m2.py --pdf-dir Representative_Guidance_PDFs --manual-evidence artifacts/m0/local-manual-03 --annex-evidence artifacts/m0/local-annex-xvi-offline --output artifacts/m1-m2/regression-m3-01
.venv/Scripts/python.exe scripts/check_batch_colab.py <manual> <2021-26> <2023-5> --evidence-dir artifacts/m0/local-manual-03 --evidence-dir artifacts/m0/local-annex-xvi-offline --evidence-dir artifacts/m1-m2/live-2021-26-json-01 --output artifacts/m4/notebook-e2e-02
.venv/Scripts/python.exe -I -m pdf_converter --input "artifacts/m3/real-inputs dev set" --format json --output-root artifacts/m3/real-runs-final --evidence-dir (x3 as above) --zip
PYTHONPATH=src .venv/Scripts/python.exe -m pdf_converter --input artifacts/m3/live-inputs --format json --output-root artifacts/m3/live-runs-02 --model-dir .cache/layout
.venv/Scripts/python.exe scripts/build_colab_batch_bundle.py
.venv/Scripts/python.exe -m compileall -q src scripts tests/unit
uv --cache-dir .uv-cache pip check --python .venv/Scripts/python.exe
```

Results:

- **150 unit tests passed** against `src/` and again against the installed
  0.2.0 wheel. New: 21 batch/CLI tests (`tests/unit/test_batch.py`), 6 notebook/
  bundle tests (`tests/unit/test_batch_colab_notebook.py`). They cover isolation,
  no retry of corrupt/scanned/deterministic failures, baseline-before-recovery
  order, raw-evidence reuse, the 3-attempt ceiling across interrupt/resume,
  run stop on environment failure then resume, quarantine of unrecorded
  promotions, refused resume (changed inputs, tampered artifact, identity), run
  lock, validated routing (with a stand-in calibrated decision), ZIP exclusions/
  links, CLI prompts/exit codes, and notebook upload/convert/resume/interrupt/
  download cells.
- Earlier single-document regression (`check_m1_m2.py`) passed after the
  pipeline refactor, zero model runs. Batch drafts for the manual and Annex XVI
  guidance are byte-identical to the earlier single-run drafts after the preamble;
  the manual's nine assets are identical.
- **Real batch, cached extraction (CLI):** 4 development PDFs (32/59/8/14 pages)
  → 3 needs_review, 1 failed (MDCG_2021-24 has no cached evidence → isolated,
  not retried), exit 2, ZIP with valid links, source checksums unchanged.
- **Notebook end-to-end (real cells, installed wheel worker, simulated Colab
  files API):** 3 real PDFs → 3 needs_review; repeating the convert cell resumed
  the same run with unchanged attempt records; ZIP index/CRC/link checks passed;
  models/worker/`_work` sentinels excluded; setup report included.
- **Live model batch** (MDCG_2021-26 8 pp + MDCG_2023-5 14 pp): 2 needs_review,
  exit 2, 267 s wall time including one-time model load; attempts took 151.8 s and
  24.0 s, consistent with models being reused for the second document (the
  earlier per-document single runs reloaded them: 128 s for 8 pages). JSON blocks
  identical to the earlier live/cached exports of the same PDFs. Source unchanged.
  Not a capacity measurement; memory was not recorded. This run used
  implementation `4e806d8f200fe81c05ef4b2f10f1a70fc099d54d319aaf7f20f8ac6483210f96`,
  i.e. before two later batch-only fixes (an unbound variable when the source
  path itself fails; locked-source `OSError` classified transient, not corrupt).
  Those changed no extraction/normalization/export code; they are covered by unit
  tests and the final cached real-PDF/notebook runs, not by a repeated live run.
- Wheel `guidance_pdf_converter-0.2.0-py3-none-any.whl` sha256
  `f27a4742ceb27fd706c4877496b7f0feb86380433d073f87aef22c9282811fbd`;
  implementation identity `e2de46bd2dbfa58a9926c65c642f2dd6982305ee70df23c95f640dc7c8a6f925`
  (installed == source). Bundle `dist/pdf-converter-colab-0.2.0.zip` sha256
  `d5b9c0a273f25006bae251d2fe5b92043605ec7e4933e4aa8817ab52e9950317`.
- Dependency check: 100 packages compatible. All six source PDF hashes match
  `SOURCES.txt`. Held-out PDFs (MDCG_2022-5_rev1, MDCG_2021-13_rev1) not converted.

## Defect found by the live run and fixed

The first live attempt hit Windows Application Control blocking
`torch_python.dll` (WinError 4551). It surfaced as `OSError` and was classified
`transient`, queueing a retry; the second document then failed with an import
error classified `environment` and the run stopped (log:
`artifacts/m3/live-run-01.log`). Fix: `marker_adapter.load_runtime` performs the
pinned-environment setup, imports and one-time model load, and the batch model
check calls it **before any document attempt**; failures stop the run without
consuming attempts. Windows native-library error codes (126, 193, 1114, 4551) are
also classified `environment`. Regression tests added. A second run with the old
check order (`artifacts/m3/live-runs-fixed`) showed the block can hit other DLLs;
the third run (`live-runs-02`) loaded successfully. The policy appears
intermittent; it was not modified or bypassed.

## Limitations and untested

- Actual Google Colab execution of the batch notebook: **untested**.
- No table-targeted recovery strategy; `needs_review` documents are not reprocessed.
- Nothing can be `validated` until the profile is calibrated (M5).
- No representative 10-50 PDF batch, memory measurement or capacity claim (M5/A10).
- Per-document downloads before the whole batch finishes are not offered; the
  download cell works at any point, including after an interruption.
- Stale `run.lock` after a hard kill is cleared automatically only on POSIX for
  a dead local process; on Windows the message asks the user to delete it.
- Live model runs on this Windows machine depend on the Application Control
  policy allowing torch/compiled extensions.
