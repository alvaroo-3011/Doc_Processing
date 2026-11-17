# PDF Converter

Standalone Marker-based converter for digital PDFs, using one Python core for
local Python and Colab. M0 feasibility and the experimental M1/M2 single-document
core are implemented. No release/accuracy claim yet. See [PROGRESS.md](PROGRESS.md).

The source PDFs and reference notebook are read-only inputs. Dependency/model
downloads are required during setup. Conversion uses local models with external
LLM integration disabled. Model licences remain those of the upstream authors.

## Milestones

M0: runtime feasibility. M1: independent document schema and exports. M2:
preservation checks and conservative exclusions. These are implemented; the
validation profile remains uncalibrated. Next: M3 batch/recovery, M4 full
CLI/notebook usability, M5 calibration/representative evaluation.

## Google Colab: single-PDF converter (0.1.1)

Use `dist/pdf-converter-colab-0.1.1.zip`, not an old M0 bundle.
Full instructions: [Colab quickstart](docs/colab-quickstart.md).

1. Unzip it locally. Open `convert_single_pdf_colab.ipynb` in Colab using
   **File → Upload notebook**, in a fresh Python 3.12/3.13 CPU runtime.
2. In setup step 1 upload exactly `guidance_pdf_converter-0.1.1-py3-none-any.whl`
   and `requirements-cpu.lock`. Do not upload the ZIP or PDF at this stage.
3. Run model setup (step 2), then upload one digital PDF (step 3).
4. Choose Markdown or JSON and inclusion flags (step 4), convert (step 5), and
   download the results ZIP (step 6). Open its `report.md` first.

It uses the same M1/M2 core in a private worker; Colab's NumPy is not replaced.
No Drive mount, API key or GPU. Repeated conversion cells show their saved
outcome, not another attempt. Changed inputs/settings require a new session;
download existing results before starting over. Error diagnostics can be
downloaded even if setup fails. Models/environments/caches/_work are excluded.

This new notebook is **locally checked, not yet live-Colab-tested**. The earlier
0.0.3 M0 probe has actual Colab evidence, but that does not certify this notebook.
All current usable exports stay `needs_review`; there is still no automatic
repair, batch conversion or resume. See [Colab checkpoint](docs/colab-single-evidence.md).

## Convert one PDF locally (M1/M2, current package 0.1.1)

After local setup below, use a **fresh** output directory:

```powershell
.venv/Scripts/python.exe -m pdf_converter.single "Representative_Guidance_PDFs/MDCG_2021-26.pdf" --output artifacts/single-new --format json --model-dir .cache/layout
```

Choose `--format markdown` for Markdown instead. Optional flags:
`--exclude-footnotes` and `--exclude-references`. Both are included by default.
Only confidently classified blocks are removed, with an exclusion log; uncertain
content stays. Source evidence and the full normalized model are never filtered.

The same callable works in Python/Jupyter (no notebook globals or prompts):

```python
from pathlib import Path
from pdf_converter.config import ExportOptions
from pdf_converter.single import convert_document

result = convert_document(
    Path("guidance.pdf"), Path("results-new"), ExportOptions("markdown"),
    model_dir=Path(".cache/layout"),
)
print(result["status"], result["artifact_location"])
```

The independent [document-v1 contract](docs/document-v1.md) has ordered pages,
blocks, cell grids, separate images and point-coordinate source regions. Markdown
uses safe HTML for uncertain tables and list-bearing pages, preserving nested
lists when rendered. Active PDF HTML and remote images are disabled.

**Every current usable export is `needs_review`.** The versioned experimental
profile is deliberately uncalibrated; it cannot promote files into `outputs/`.
Drafts go into `review/<document-key>/document.UNVERIFIED.json` or `.md`, alongside
source copy, assets, `validation.json` and `issues.json`. Raw extraction, fresh
source words/table geometry, full normalized JSON and identities are in
`diagnostics/<document-key>/attempt-01/`. The manifest inventories checksums.

This command/API runs one recorded cycle. No batch, automatic repairs, retries or
resume yet. The command's JSON status/manifest is authoritative; the focused
development command does not yet implement the future batch CLI's exit codes.

To reuse an intact M0 or single-document extraction **without running models**:

```powershell
.venv/Scripts/python.exe -m pdf_converter.single "Representative_Guidance_PDFs/MDCG_2023-5.pdf" --output artifacts/cached-new --format markdown --evidence-dir artifacts/m0/local-annex-xvi-offline
```

Reuse verifies source/configuration identity and records hashes of read evidence.
The newer single-document cache also verifies its recorded raw/image checksums.
Historical M0 raw files had no recorded checksum; they are explicitly unverified
evidence, not authenticated truth. Source evidence is recollected read-only.

Evidence and limitations: [M1/M2 checkpoint](docs/m1-m2-evidence.md).

### M1/M2 checks

```powershell
.venv/Scripts/python.exe -m pytest tests/unit
.venv/Scripts/python.exe scripts/check_m1_m2.py --pdf-dir Representative_Guidance_PDFs --manual-evidence artifacts/m0/local-manual-03 --annex-evidence artifacts/m0/local-annex-xvi-offline --output artifacts/m1-m2/regression-new
.venv/Scripts/python.exe scripts/run_single_offline.py Representative_Guidance_PDFs/MDCG_2021-26.pdf --output artifacts/m1-m2/live-new --model-dir .cache/layout --format json
```

The first is model-free; the second uses real development PDFs/cached extraction;
only the third loads models. The offline scripts block Python socket connects,
not OS-level networking. Use fresh destinations, and do not repeat an expensive
successful conversion merely to regenerate another export.

If this Windows sandbox cannot write its default pytest temporary directory,
create `artifacts/checks`, then add `--basetemp artifacts/checks/pytest-new` to the
pytest command (use a new name). No security policy changes are needed.

## Local setup

M0 has real-conversion evidence on Windows/Python 3.12.10 and 3.13.7 and actual
Colab 3.13.16. The new M1/M2 checks and live conversion ran on Windows/Python
3.12.10. A new 3.13.7 test launch was blocked by Windows Application Control;
the policy was left intact. M1/M2 in actual Colab/local Jupyter remains untested.

From this project directory, with uv 0.8.14 available:

```powershell
uv venv --python python .venv
uv pip sync --python .venv/Scripts/python.exe --torch-backend cpu requirements-cpu.lock
uv pip install --python .venv/Scripts/python.exe --no-deps --no-build-isolation -e .
.venv/Scripts/python.exe -m pdf_converter.feasibility prepare --model-dir .cache/layout
```

The full lock pins dependencies, including development tools. `--torch-backend
cpu` scopes the official PyTorch index to torch packages. Do not substitute a
global extra-index setting. The model and font identity/checksums are verified
before conversion. Setup requires network access; extraction uses local CPU
models, with OCR and all external LLM services disabled.

## M0 extraction probe

```powershell
.venv/Scripts/python.exe -m pdf_converter.feasibility run "Representative_Guidance_PDFs/Borderline_Classification_Manual_v5_April_2026.pdf" --output artifacts/m0/manual-new --model-dir .cache/layout
```

Use a **new output directory** each time. This is a one-document feasibility
probe, not the future batch CLI. It writes raw Marker JSON, independent source
text/table evidence, environment/model identities, a source copy, page-linked
images and a Markdown draft. Every draft is `needs_review`, stored under
`review/` with an `UNVERIFIED` notice. Additional source-image crops preserve
embedded image regions that Marker misses. Vector diagrams and crop accuracy
still need validation. There are no automatic retries or resume yet.

Actual local evidence is in [docs/m0-evidence.md](docs/m0-evidence.md).
The 32-page manual and 14-page Annex XVI guidance both ran; known TOC/table
corruption and dropped cell text prevent validated status. The 11-table count
agreement in the latter did **not** establish correct extraction.

## Checks and package build

```powershell
.venv/Scripts/python.exe -m pytest tests/unit
uv pip check --python .venv/Scripts/python.exe
.venv/Scripts/python.exe -m build --wheel --no-isolation
.venv/Scripts/python.exe scripts/build_single_colab_bundle.py
```

Single-PDF bundle builds create `dist/pdf-converter-colab-0.1.1.zip` and refuse to
overwrite an existing archive. Use `--output <new-zip-path>` for another build.
The legacy `scripts/build_colab_bundle.py` remains tied to the M0 notebook's own
historical wheel, rather than accidentally packaging it with the new version.

If a sandbox denies build temporary files, use project-local temporary storage
for this subprocess only (create `artifacts/checks` first):

```powershell
.venv/Scripts/python.exe -c "import os,subprocess,sys; from pathlib import Path; task_env=dict(os.environ, TMP=str(Path('artifacts/checks').resolve()), TEMP=str(Path('artifacts/checks').resolve())); subprocess.run([sys.executable,'-m','build','--wheel','--no-isolation'],env=task_env,check=True)"
```

After activating `.venv`, `python -m pytest tests/unit` is the equivalent fast
check. The tests do not import Marker/torch or download models.

Opt-in real-PDF integration check (runs models; use a fresh destination):

```powershell
.venv/Scripts/python.exe scripts/run_m0_offline.py "Representative_Guidance_PDFs/MDCG_2023-5.pdf" --output artifacts/m0/offline-new --model-dir .cache/layout
```

This blocks Python socket connections and records any attempted addresses.
It does not assert extraction accuracy. Do not repeatedly rerun successful
model conversions without a concrete regression to investigate.

Source rendering for visual checks:

```powershell
.venv/Scripts/python.exe scripts/render_m0_pages.py "Representative_Guidance_PDFs/MDCG_2023-5.pdf" --output artifacts/m0/page-review --pages 8 14
```

## Legacy M0 Colab feasibility test (reference only)

Save existing results first (the old notebook's last download cell still works
after a recorded conversion failure). Open the **0.0.3** notebook from the historical
`dist/m0-colab-bundle.zip` in a fresh Colab Python 3.12/3.13 CPU session.

1. Setup: upload `guidance_pdf_converter-0.0.3-py3-none-any.whl` and
   `requirements-cpu.lock` from the bundle. Setup installs uv into a private target
   and the full lock/wheel into a new virtual environment. It leaves the kernel's
   packages alone and checks real imports before allowing a PDF upload.
2. Continue with model/font setup in the private worker; no kernel restart needed.
3. Upload one PDF (use the Borderline Classification Manual for comparison).
4. Convert through the same core CLI in a fresh worker process, then download ZIP.

The kernel handles files and display only; all core commands use the private
interpreter's `python -I`. This excludes inherited Python import paths and user
site packages. No Drive mount is required. All dependency/model pins are unchanged.

If you repeat the conversion cell, it displays the saved result, including any
original failure, without another attempt. Different inputs cannot reuse that
saved result. Artifacts are never overwritten; there is no automatic retry here.
An import failure is captured by the setup preflight as `runtime-check.json`;
the final download cell can export that report even before a PDF is uploaded.

Version 0.0.3 completed the 32-page manual in actual Colab Python 3.13.16 in
53.71 seconds. The downloaded ZIP was inspected locally: worker preflight passes,
all 99 pins match, all pages are accounted for, the source copy matches the
original, and all nine saved image links/files check out. The earlier shared-kernel
NumPy failure was absent. See [Colab result review](docs/m0-colab-review.md).

M0 runtime feasibility is complete, with extraction quality still `needs_review`:
known TOC/index omissions and table defects persist. These are not validated
outputs or release acceptance. The test covers one Colab PDF, not batch capacity
or every notebook interaction. No repeat of this successful smoke run is needed.
Other Python minor versions remain outside the supported range.

The historical `m0_feasibility_colab.ipynb` source accepts the **0.1.0** wheel and
still runs only the M0 probe. Both old bundles remain unchanged. For M1/M2 use
the new **0.1.1 single-PDF notebook** above instead. Live Colab confirmation of
the new notebook and release-acceptance/held-out evaluation are still pending.

