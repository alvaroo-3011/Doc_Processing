# Single-PDF Colab integration checkpoint — 16 October 2026

Version **0.1.1** exposes the existing M1/M2 core through a new six-step Colab
notebook. This is the single-document portion of M4, explicitly prioritized by
the user before M3. It is **not** a batch scheduler, recovery/resume feature,
complete M4 milestone, or release acceptance.

## Implemented

- `notebooks/convert_single_pdf_colab.ipynb`: private pinned worker setup/import
  checks, model/font setup, one-PDF upload, Markdown/JSON choice, independent
  footnote/reference flags, conversion, report display and download.
- Setup retains uv 0.8.14 and all 99 dependency pins. It verifies the lock checksum,
  does not import conversion dependencies into the Colab kernel or replace its
  NumPy, and clears stale selections on a new setup. Setup failures are captured
  before a PDF upload; the last cell has a stdlib-only diagnostic ZIP fallback.
- `pdf_converter.colab`: shared worker boundary around `single.convert_document`.
  It durably records the request before PDF preflight/model work. Identical reruns
  show their saved success/review/failure without another extraction; source,
  options/profile/core changes and damaged artifacts stop without overwriting.
  Unfinished requests are never reported as completed. No recovery/resume implied.
- Readable `report.md` and machine-readable `report.json`, with status, source
  identity, settings, flagged pages, finding counts and errors/reasons.
- Fresh atomic ZIP per download, including report/manifest/review/outputs/diagnostics
  plus operation/runtime diagnostics and checksum inventory. Dependency/model
  folders, uploaded input folder and `_work/` are not included. Symlinked
  deliverable paths are rejected. No automatic publication or remote service.
- `scripts/build_single_colab_bundle.py`: version/lock/notebook-output checks,
  required wheel components, CRC and checksum index; non-overwriting versioned
  bundle with notebook, wheel, lock and `START_HERE.md`.
- Existing M0 notebook/bundles retained. Its legacy builder now selects that
  notebook's historical wheel, independently of the current package version.

The extraction/normalization/table/validation/rendering algorithms, acceptance
profile, document schema, model/font identities and dependency pins did **not**
change. App version and implementation fingerprints change normally. Every usable
export remains **needs_review / UNVERIFIED**.

## Checks actually run

Windows CPython 3.12.10, existing locked CPU environment. The regular 0.1.1 wheel
was built, then installed `--no-deps` into the isolated `.venv` for the worker
check. This is not a new 99-package clean installation.

```powershell
.venv/Scripts/python.exe -m pytest tests/unit -q --basetemp artifacts/checks/pytest-colab-02
.venv/Scripts/python.exe -m pytest tests/unit -q --basetemp artifacts/checks/pytest-colab-03
.venv/Scripts/python.exe -m pytest tests/unit -q --basetemp artifacts/checks/pytest-colab-final
uv --cache-dir .uv-cache pip install --python .venv/Scripts/python.exe --no-deps --link-mode copy dist/guidance_pdf_converter-0.1.1-py3-none-any.whl
.venv/Scripts/python.exe scripts/check_single_colab.py Representative_Guidance_PDFs/Borderline_Classification_Manual_v5_April_2026.pdf --evidence-dir artifacts/m0/local-manual-03 --output artifacts/colab-single/notebook-e2e-01
```

The first unit checkpoint passed **118 tests**, the next **121**, and the final
run **122 tests in 10.27 seconds**, including an inert report-filename regression.
Tests execute the real notebook cells with a mocked Colab
files API/installer, including simulated Python 3.12/3.13 acceptance and other
minor-version rejection, poisoned kernel imports, setup failure/download fallback,
out-of-order guards, flag forwarding, safe filenames, source preservation,
saved errors/interrupts, changed settings, artifact tampering, archive exclusions
and checksum inventories. These are not live Google-runtime tests.

### Real-PDF notebook-flow check

`artifacts/colab-single/notebook-e2e-01/audit.json`: **passed**.

After the final report escaping fix and package rebuild, the same check was rerun
with `--output artifacts/colab-single/notebook-e2e-final`: **passed** with both
formats, one attempt per case, nine assets, and matching source hashes. The
installed regular wheel, source files and final bundle match.

The real notebook upload/choice/convert/download cells executed locally. The
conversion and download cells launched the **actual installed 0.1.1 worker** via
`python -I`. Only the extraction input was explicitly switched from model_dir to
cached M0 evidence, so no unchanged model conversion was repeated. Source text,
tables/geometry and image crops were recollected by the same M1/M2 core.

| Case | Original pages | Assets | Export checks after ZIP/unzip | Repeated conversion |
| --- | --- | --- | --- | --- |
| Markdown, defaults included | 32 | 9 | Passed | Still exactly one attempt |
| JSON, both exclusions requested | 32 | 9 | Passed | Still exactly one attempt |

The JSON case excluded one confidently identified footnote; bibliography removal
is not claimed. Raw/full evidence retained excluded content. Both draft formats
retain the known extraction warnings and remain under review, not outputs.

Archive CRC/index checks passed; actual extracted exports passed text/grid/image
link checks. Source copy and uploaded bytes match the original SHA-256. Sentinels
in model/environment/_work folders were absent from the ZIP. Repeated conversion
left the core attempt manifest and operation record byte-identical.

The Colab upload/download API and setup/model readiness were **simulated** for this
local flow test. A fake health report is clearly labelled as simulated inside the
test artifacts. No live Colab preflight, browser upload, bootstrap download or
Google runtime execution is claimed by this test. It is reproducible using a new
output path; see the script's docstring.

## Files changed and limitations

Final distribution: `dist/pdf-converter-colab-0.1.1.zip`, with exactly five entries:
the 0.1.1 wheel, pinned lock, new notebook, START_HERE.md and bundle-index.json.
CRC, each index checksum and embedded/current wheel byte identity passed.

- Bundle SHA-256: `21d3a81f4c16fdbe89e94c62eff2fdf67f8891b92e694ace2701b88849dc724e`.
- Wheel SHA-256: `1c7ae7d89da8a48d6fa5f8a7520cfe3be571aca5a225c1a174b518e04163ce9d`.
- `artifacts/colab-single/artifact-check.json` records the implementation identity
  and source-preservation check. Fourteen shared M1/M2 algorithm/schema files are
  byte-identical between 0.1.0 and 0.1.1; only app version and new bridge differ.
- Dependency check passed (100 packages); compile checks passed. All six source
  PDF hashes and the reference notebook still match their original inventory.
- An intermediate, not-delivered 0.1.1 bundle was recoverably retained as
  `artifacts/colab-single/pre-final-bundle.zip` before the report-safety rebuild;
  the user-facing dist bundle is the final one. Historical M0 bundles are unchanged.

Added notebook, worker bridge, single-bundle builder, local notebook-flow checker,
unit tests and quickstart/evidence docs; updated package version, README/PROGRESS
and legacy bundle version selection/test. No original PDF, reference notebook or
RAG repository is modified. Old 0.0.3/0.1.0 bundles remain intact.

**Still untested:** live Colab 0.1.1 setup/model/conversion/download and an actual
new Google Python 3.13 runtime. The earlier 0.0.3 feasibility run does not certify
these changes. A prior Windows 3.13 launch was policy-blocked; no control is
weakened or bypassed here. Cross-runtime tests are simulations, not an accuracy or
compatibility guarantee. Session expiry still requires downloading beforehand.

Known M1/M2 limitations remain: uncalibrated matching/checks, known missing text/
table damage, no automatic repairs/OCR/batch/resume, incomplete vector/caption/
crop-rotation alignment evidence and no held-out release evaluation.

Next concrete check: open the new notebook in a fresh Colab 3.12/3.13 CPU session,
follow `START_HERE.md`, run the same manual, download its result ZIP, and inspect
the actual worker report, source hashes, status/routing and relative assets locally.
