# Project progress

## Maintenance checkpoint — 2026-11-17 — private GitHub publication

At the user's explicit request, initialized local Git on `main` and published
the source to the private repository
[alvaroo-3011/Doc_Processing](https://github.com/alvaroo-3011/Doc_Processing).
The repository was created private and its visibility rechecked before upload.
Initial source commit `c1db4135556149e0a40ad454bd24c802ca1819e2` was pushed;
authenticated GitHub verification confirmed private visibility, matching local/
remote main commits and identical 52-file inventories. This entry records that
source push; a subsequent documentation-only checkpoint does not change app code.

Only application code, owned clean notebooks, tests, lock/configuration and
documentation/source inventory are tracked. PDFs, the original reference notebook,
generated results, ZIPs/wheels, model caches, environments and publication helper/
diagnostics remain local/ignored. Expanded `.gitignore` to protect PDFs anywhere,
environment variants and private-key files. The staged file/secret-pattern check
passed. `.gitattributes` preserves LF on checkout so the pinned lock checksum and
source/schema bytes are consistent between Windows and Colab clones. Both
published notebooks have no saved outputs; this is not a formal
security audit. No originals or RAG files were changed or uploaded.

Check rerun: `.venv/Scripts/python.exe -m pytest tests/unit -q --basetemp
artifacts/checks/pytest-publish-20261117` — **122 passed in 22.23 seconds**.
No expensive model conversion was repeated. Local publication evidence is in
ignored `artifacts/github-publication.json`; it contains repository/commit
verification, not credentials. Existing Git authentication was used without
committing tokens or changing global packages. Application version remains 0.1.1;
the live Colab confirmation and M3/full M4/M5 work below remain pending.

## Current checkpoint — 2026-10-16 — single-PDF Colab notebook implemented

At the user's request, the single-PDF part of M4 was prioritized before M3.
Version 0.1.1 adds `convert_single_pdf_colab.ipynb` and its versioned distribution
bundle, calling the same M1/M2 core through a private worker. See
[docs/colab-single-evidence.md](docs/colab-single-evidence.md) and
[docs/colab-quickstart.md](docs/colab-quickstart.md). Local notebook/worker/ZIP
checks pass; a live Google Colab session is still untested. No M3 or full M4/M5
completion, calibrated accuracy or validated-document claim.

### Earlier M1/M2 checkpoint

M1 (single-document model/exports) and M2 (independent checks/exclusions/uncertain
outcomes) are implemented in version 0.1.0. See
[docs/m1-m2-evidence.md](docs/m1-m2-evidence.md) for commands, actual checks and
limits. M2 completion means conservative validation functionality, **not** a
calibrated accuracy claim. All current usable documents remain needs_review.
Next coherent milestone: M3 batch/recovery and safe resume; no M3 implementation
or release acceptance is claimed.

### Earlier M0 checkpoint

The downloaded actual Colab result has been reviewed. See
[docs/m0-colab-review.md](docs/m0-colab-review.md) and the final checkpoint below.
Historical setup/investigation entries retain the evidence available at the time.
Runtime feasibility is complete; known content loss still blocks validated
exports and release readiness. The historical entries below describe M0.

- Read AGENTS.md, PRD.md, DESIGN.md, and architecture.md. The project initially
  contains only these documents, one reference notebook, and six PDFs plus
  SOURCES.txt. `git status --short` reports that this is not a Git repository.
- Local interpreter: Windows, CPython 3.12.10; uv 0.8.14. `nvidia-smi` is absent.
  CIM hardware inspection was denied; psutil subsequently measured physical RAM
  as 8,474,308,608 bytes. The adapter explicitly selects CPU.
- Reference notebook: 36 cells, SHA-256
  `b551e82e50b5480c025bef8b4a48d2469aa64673c210760f0e55014a1a128ecc`.
  Inspected source without executing cells. It requests Marker 2.0.0,
  pdfplumber 0.11.9, Pillow 10.4.0; disables image extraction, mounts Drive,
  assumes first-row headers in multirow tables, and defines
  `replace_marker_tables` four times (cells 7, 18, 20, 32). Count/vertical-order
  matching and 0.98 page-token acceptance are unsuitable validation evidence.
  Reuse only the separation of extraction/raw saving and independent table
  candidate collection. No notebook code is copied into the executable core.
- Tested Marker 2.0.0 / Surya 0.22.1 / torch 2.14.1+cpu / torchvision 0.29.1+cpu /
  transformers 5.19.0 / pdftext 0.7.1 / pdfplumber 0.11.9 / Pillow 10.4.0.
  All 99 third-party packages are frozen in `requirements-cpu.lock`.
- Network access from sandbox Python failed DNS resolution; the official PyPI
  metadata read succeeded with approved network access.

| Milestone | Status / missing evidence |
| --- | --- |
| M0 feasibility | Complete with limitations: local + Colab real-PDF run and downloaded ZIP inspection |
| M1 single document | Implemented: document-v1, shared JSON/Markdown, images/provenance, source-backed fixtures |
| M2 validation | Implemented conservatively: regional table/source/export checks, exclusions, explicit uncertainty; calibration still pending |
| M3 batch/recovery | Implemented 2026-12-05 (0.2.0): preflight, baseline-then-recovery passes, classified errors, ≤3 attempts incl. resume, atomic promotion, manifest/reports, safe resume, run lock. Table-repair strategies await M5 calibration; live model batch blocked by local Application Control |
| M4 usability | Implemented 2026-12-05 (0.2.0): `python -m pdf_converter` CLI, batch Colab notebook + bundle, portable ZIP, docs. Live Colab run still pending |
| M5 evaluation | Not started; reserve two PDFs as held-out inputs before conversions |

No source PDF, reference notebook, or existing RAG artifact has been modified.

## Implementation and evidence

Full findings, observed defects, model identities, source inventory and runtime
limits: [docs/m0-evidence.md](docs/m0-evidence.md). Both actual exports remain
needs_review; the extracted content is not release-ready.

- `.venv` is isolated to this project. Dependency compatibility check passed.
- Six PDFs total 148 pages. Final hashes/page counts match SOURCES.txt. Notebook
  checksum is unchanged. Held out: MDCG_2022-5_rev1 and MDCG_2021-13_rev1; only
  their metadata/hash/page counts were inspected.
- Model revision: `datalab-to/surya_layout2` at
  `0aee81d5fd9275c0582e545bf3a56944b1e75679`. Layout + order file checksums are in
  `.cache/layout/identity.json` and completed manifests. Font v7.0 SHA-256:
  `882afbab965608c2d2bc627fd8016b962aa5a6be2d358f9de24a7b5967c5632e`.
- Marker normally uses a persistent Surya helper server. The pinned adapter
  directly calls the same local detection/order primitives in one Python process.
  Autostarts/endpoints are disabled or rejected. No external LLM service is used.
- Manual: three development attempts, with the first two failures retained.
  First initialization failed on the missing font's DNS request; the original
  artifact URL then returned 403 during setup. Official GoNoto v7.0 succeeded.
  Second attempt exposed the need for a reading-order model on a textless page;
  the third completed. No source modification, hidden retry, or discarded evidence.
- `artifacts/m0/local-manual-03`: 32 pages, 53.575 s, 593,498,112-byte RSS after;
  all page markers and source/copy hash checks match. Four TOC blocks contain
  column errors/omissions. Marker emitted four crops, missing badges on pages
  21–22. Independent capture preserves all five embedded source-image regions
  in `review/source-images.md`, with provenance in the supplemental JSON.
- `artifacts/m0/local-annex-xvi-offline`: 14 pages, 73.500 s, 579,502,080-byte RSS
  after. Actual run blocked socket connects and observed zero attempts. All pages
  and source hashes match. Eleven tables from both extractors nevertheless contain
  dropped lines and incorrect columns on inspected PDF pages 8 and 14. Footnotes
  14–17 were retained on page 8. Counts are diagnostic only.
- The manual's sampled source pages 17/20/32 and the guidance's table pages 8/14
  were visually inspected against actual JSON/Markdown; further source pages were
  rendered for later review. No all-cell or all-page accuracy claim.
- All nine image links across the manual draft/source-image inventory resolve;
  all linked images decode. Vector figure coverage remains untested.

## Exact commands/checks run

From the project root (PowerShell; initial installation/downloads required
approved network access):

```powershell
uv venv --python python .venv
# Initial resolver trial installed the pinned Marker/Surya/pdfplumber/Pillow/dev
# packages with uv pip install --torch-backend cpu; all resolved pins were frozen.
uv pip install --python .venv/Scripts/python.exe --no-deps --no-build-isolation -e .
.venv/Scripts/python.exe -m pdf_converter.feasibility prepare --model-dir .cache/layout
.venv/Scripts/python.exe -m pdf_converter.feasibility run Representative_Guidance_PDFs/Borderline_Classification_Manual_v5_April_2026.pdf --output artifacts/m0/local-manual-03 --model-dir .cache/layout
uv pip check --python .venv/Scripts/python.exe
.venv/Scripts/python.exe -m pytest tests/unit -q
.venv/Scripts/python.exe -m build --wheel --no-isolation
.venv/Scripts/python.exe scripts/build_colab_bundle.py
uv pip compile requirements-cpu.lock --torch-backend cpu --python-version 3.12 --python-platform x86_64-manylinux_2_28 --output-file artifacts/m0/colab-linux-resolution.txt --quiet
.venv/Scripts/python.exe scripts/render_m0_pages.py Representative_Guidance_PDFs/Borderline_Classification_Manual_v5_April_2026.pdf --output artifacts/m0/local-manual-03/diagnostics/visual --pages 1 16 17 20 21 28 32
.venv/Scripts/python.exe scripts/render_m0_pages.py Representative_Guidance_PDFs/MDCG_2023-5.pdf --output artifacts/m0/local-annex-xvi-offline/diagnostics/visual --pages 1 7 8 11 14
```

The successful offline conversion used an inline Python harness which replaced
`socket.socket.connect` with a rejecting callback, called `run_probe` for
MDCG_2023-5 with output `artifacts/m0/local-annex-xvi-offline`, and printed
`NETWORK_CONNECT_ATTEMPTS []`. `scripts/run_m0_offline.py` now packages that same
check; do not infer that the script itself was used for the original run.

Results so far: 16 fast tests passed (2.11 s), `uv pip check` reports all installed
packages compatible, wheel and three-file Colab ZIP built, Linux dependency
resolution succeeded, nbformat validation and compilation of each notebook code
cell passed. The sandbox blocked temporary-directory access in one build/test
attempt; approved execution of the same checks succeeded. A first Linux resolver
trial with a global PyTorch extra-index failed index selection; the final lock
uses uv's torch-only backend scoping and resolves successfully. These failures
were environment/setup investigations, not successful validation runs.

Final reproducibility check also passed in a second fresh local environment:

```powershell
uv venv --python python .venv-repro
uv pip sync --python .venv-repro/Scripts/python.exe --torch-backend cpu --offline requirements-cpu.lock
uv pip install --python .venv-repro/Scripts/python.exe --no-deps --offline dist/guidance_pdf_converter-0.0.1-py3-none-any.whl
.venv-repro/Scripts/python.exe -m pytest tests/unit -q
uv pip check --python .venv-repro/Scripts/python.exe
```

All 99 locked third-party packages installed from the cache, the built wheel
installed without dependency changes, 16 tests passed in 3.38 s, and all 100
installed distributions were compatible. No models were loaded or conversions
repeated for this check. Final wheel SHA-256:
`55a1a273e14c8413cce415d0c8e6d5717b89adbc05b0da3984eca38ccf6d45c7`.
The Colab ZIP passes archive CRC verification and contains exactly the notebook,
wheel and lock, with no PDFs/model weights. This ZIP is the setup bundle, not a
downloaded Colab result archive.

## Changed/new files and next action

- `.gitignore`, `pyproject.toml`, `requirements-cpu.lock`: local isolation, pins,
  generated/user-data exclusions, package build.
- `src/pdf_converter/{__init__,storage,marker_adapter,feasibility}.py`: lightweight
  imports, atomic evidence, explicit setup, one shared local-model probe.
- `tests/unit/test_feasibility.py`: path safety, source preservation, durable
  errors/interrupts, uncertain-output routing, page IDs and export image links.
- `notebooks/m0_feasibility_colab.ipynb`: thin setup/upload/shared-run/download test.
- `scripts/{build_colab_bundle,render_m0_pages,run_m0_offline}.py`: build, review,
  offline evidence helpers.
- `README.md`, `PROGRESS.md`, `docs/m0-evidence.md`: runnable instructions and limits.
- Ignored artifacts: `.venv`, `.venv-repro`, `.uv-cache`, `.cache/layout`,
  `artifacts/m0`, `dist/`, build metadata. No Git repository was initialized,
  no commits/push/publication occurred. Review local files directly.

Next concrete runtime step: open `notebooks/m0_feasibility_colab.ipynb` in a fresh
Colab Python 3.12 CPU session, use `dist/m0-colab-bundle.zip`, upload the same
manual, download results, and record environment/table/image/link findings.
That runtime and a complete local Jupyter execution were unavailable here;
Colab upload/download and its downloaded ZIP remain untested.

Next independent implementation: M1 normalized document-v1 schema + dual exports,
with source-backed fixtures for the observed TOC/data-table losses. M2 must then
block those losses before any validated promotion; no thresholds are calibrated.
Do not rerun the expensive successful conversions merely to recreate evidence.

## Follow-up — Colab Python 3.13 guard failure

User reported Colab Python 3.13.16 being rejected immediately by the original
notebook's strict Python 3.12 guard. This was an application gate, before
dependency installation or PDF/model processing. Version 0.0.1's wheel metadata
also required `<3.13`, so removing the notebook check alone would not fix setup.

Investigation: the unchanged lock resolves for Linux x86_64/Python 3.13 with
binary packages only. Official PyPI Pillow 10.4.0 artifacts include cp313 wheels;
the actual wheel inventory and install were checked instead of inferring support
from documentation. Initial sandbox DNS lookup failed; approved access succeeded.

Downloaded CPython 3.13.7 into project-local `.cache/python` using uv 0.8.14,
created `.venv-py313`, and installed all 99 packages at the original pins. No
global Python installation or dependency/model/config change. The local uv
release supplies 3.13.7 for this test; it is not the user's exact Colab 3.13.16
runtime. No actual Colab success is inferred.

Changes:

- `pyproject.toml` and `src/pdf_converter/__init__.py`: version 0.0.2; package
  Python range now `>=3.12,<3.14`.
- Notebook guard accepts 3.12/3.13 and reports runtime identity; upload prompts
  and wheel selection consistently use 0.0.2. Unknown minor versions still stop.
- `scripts/build_colab_bundle.py` reads the package version from pyproject, so
  it cannot silently package the old hard-coded wheel after a version bump.
- Added actual notebook-setup-cell regressions for 3.12.10, reported 3.13.16,
  rejected 3.11/3.14, and matching package metadata; installs/uploads are mocked.
- `.gitignore` excludes the new environment. The lock changed only its explanatory
  header; every dependency pin remains unchanged.
- Rebuilt `dist/guidance_pdf_converter-0.0.2-py3-none-any.whl` and
  `dist/m0-colab-bundle.zip`. The original wheel remains available for historical
  reproduction; the current bundle contains only the updated wheel/lock/notebook.

Commands/results:

```powershell
uv pip compile requirements-cpu.lock --torch-backend cpu --python-version 3.13 --python-platform x86_64-manylinux_2_28 --no-build --output-file artifacts/m0/colab-python313-resolution.txt --quiet
# UV_CACHE_DIR=.uv-cache and UV_PYTHON_INSTALL_DIR=.cache/python, set locally:
uv venv --python 3.13.7 --managed-python .venv-py313
uv pip sync --python .venv-py313/Scripts/python.exe --torch-backend cpu --no-build requirements-cpu.lock
.venv/Scripts/python.exe -m build --wheel --no-isolation
.venv/Scripts/python.exe scripts/build_colab_bundle.py
uv pip install --python .venv-py313/Scripts/python.exe --no-deps --offline dist/guidance_pdf_converter-0.0.2-py3-none-any.whl
uv pip check --python .venv-py313/Scripts/python.exe
.venv-py313/Scripts/python.exe -m pytest tests/unit -q
.venv/Scripts/python.exe -m pytest tests/unit -q
.venv-py313/Scripts/python.exe scripts/run_m0_offline.py Representative_Guidance_PDFs/MDCG_2023-5.pdf --output artifacts/m0/python313-annex-xvi-offline --model-dir .cache/layout
```

Resolution, binary install and dependency check passed (100 installed packages).
21 tests passed on 3.13.7 (2.06 s) and 3.12.10 (1.60 s). nbformat validation,
all code-cell compilation, ZIP CRC and notebook-content checks passed. The built
wheel confirms version 0.0.2 and Requires-Python `<3.14,>=3.12`.

The Python 3.13 full-stack import check failed because Windows Application Control
blocked `sklearn.decomposition._cdnmf_fast` (ImportError: DLL load failed).
This is separate from the reported Colab guard error. No Windows policy/control
was weakened or bypassed. Pillow PNG round-trip and torch CPU tensor operations
passed under 3.13.7. Full model conversion on this interpreter is not claimed.
The offline 3.13 regression was started because the runtime changed, but its
terminal outcome is recorded separately below. Extraction settings and model
bytes are unchanged. M0 remains open for actual Colab model/upload/download evidence.

New wheel SHA-256:
`3d90e3000b2852125fd8c9caaaa00be101141ec2896565388fa3bf42231a5885`.
The original notebook hash is still
`b551e82e50b5480c025bef8b4a48d2469aa64673c210760f0e55014a1a128ecc`.

Next action: open the updated notebook from the current bundle in Colab and
upload the **0.0.2** wheel and current lock when prompted. The old notebook copy
already loaded in Colab will not update by itself.

Final 3.13 runtime outcome: the separate offline real-PDF process completed
successfully under Python 3.13.7, despite the standalone import-check process's
Windows DLL block. No policy change or bypass was attempted. The cause of the
different process outcomes is not established.

`artifacts/m0/python313-annex-xvi-offline`: package 0.0.2; 14 pages; 11 tables;
363.381 seconds including first imports; RSS after 688,340,992 bytes; all
1-based page markers accounted for; matching original/copy checksums; no network
connection attempts (persisted `network-check.json`). Raw JSON is structurally
identical to the prior 3.12 run, and saved Markdown is byte-for-byte identical.
The known table content/column defects therefore persist; status remains
needs_review. No extra source-page rendering or model rerun was needed.

The final notebook/bundle documentation was updated to reflect this successful
local conversion while retaining the lack of actual Colab 3.13.16 evidence.

## Checkpoint — 2026-10-16 — Colab NumPy failure / isolated worker 0.0.3

User evidence: the initial conversion manifest is `failed`, 22.841 seconds,
RSS 527,806,464 bytes, ImportError `cannot import name '_slice' from
'numpy._core.umath'` in `/usr/local/lib/python3.13/dist-packages`. A later cell
execution raises FileExistsError because that attempt already created `result`.
Its finally block prints the stale failure manifest. The second traceback is
not a new NumPy extraction failure. No full first traceback, exact NumPy version,
input hash or full Colab export was provided, so root-version conflict and
source preservation cannot be established from this message alone.

Decision: preserve all pins; install/run the core in a private venv, instead of
replacing Colab's packages or relying on kernel restart to clear preloaded NumPy.
The kernel now handles upload/download only. Every worker command uses its own
interpreter with `-I`. A new preflight imports real NumPy/SciPy/sklearn/Marker and
tests compiled operations before model setup or PDF upload. Its JSON captures
versions, import path and full errors, and can be downloaded on failure.

Changes:

- Package/wheel version 0.0.3. `runtime_check.py` adds the explicit isolated worker
  check without model downloads. Existing extraction modules are unchanged.
- Notebook bootstraps pinned uv 0.8.14 in a private `pip --target` directory,
  calls that target's explicit binary (never a possibly different global uv),
  creates a venv without system-site packages, syncs the unchanged CPU lock and
  installs the matching wheel there. No kernel dependency mutation or restart.
- Conversion-cell reruns show the saved matching manifest, preserving its original
  error and consuming no additional attempt. Missing manifests and changed inputs
  stop. Uploaded PDFs are not overwritten with different bytes. No auto-retry.
- ZIP includes result artifacts and runtime-check JSON, excluding models/venvs.
- Added actual notebook-cell and preflight-error tests; poisoned-kernel fixture
  reproduces the reported import name without attempting to mimic all of Colab.
- Updated README, evidence notes, and the 0.0.3 bundle. Previous wheel versions and
  original references remain intact. Still no Git repository or RAG changes.

Commands and actual evidence:

```powershell
python -m pip install --target .cache/colab-bootstrap --no-deps --only-binary=:all: uv==0.8.14
.cache/colab-bootstrap/bin/uv.exe --version
# The module bootstrap command was checked too; final notebook uses explicit bin:
# PYTHONPATH=.cache/colab-bootstrap, UV_CACHE_DIR=.uv-cache
python -m uv venv --python .venv-py313/Scripts/python.exe .cache/notebook-worker-venv-smoke
.venv/Scripts/python.exe -m pytest tests/unit -q
.venv/Scripts/python.exe -m build --wheel --no-isolation
.venv/Scripts/python.exe scripts/build_colab_bundle.py
uv pip install --python .venv-py313/Scripts/python.exe --no-deps --offline dist/guidance_pdf_converter-0.0.3-py3-none-any.whl
.cache/colab-bootstrap/bin/uv.exe pip check --python .venv-py313/Scripts/python.exe
# Set PYTHONPATH=tests/fixtures/poisoned_kernel in this command's process only:
.venv-py313/Scripts/python.exe -I -m pdf_converter.runtime_check --output artifacts/m0/isolated-worker-003/runtime-check.json
```

31 unit tests pass (1.63 s on final behavioral code). Dependency check reports
100 compatible installed packages. Actual private worker preflight passes on
Python 3.13.7 with NumPy 2.5.4 loaded from `.venv-py313/Lib/site-packages/numpy`.
The same poisoned parent PYTHONPATH without `-I` reproduces ImportError `_slice`.
This demonstrates isolation against the tested contamination mechanism, not a
full reproduction of the user's installation. Runtime-check JSON is retained.
Notebook schema/cell compilation and bundle CRC/content checks passed.

Final 0.0.3 wheel SHA-256:
`9c18b36dc4ef1dcc1e07c7d55d9806d7d3fc31512a6b9238a796a66df650375e`.
Archive comparison confirms `feasibility.py`, `marker_adapter.py`, and `storage.py`
are byte-identical between wheels 0.0.2 and 0.0.3; only version/preflight and
notebook entry behavior changed. Every bundled file matches its final local file.

No models were rerun: extraction source and model/config identities did not
change, and the prior 3.12/3.13 real-PDF results are cached. Successful 0.0.3 Colab
conversion and downloaded ZIP inspection remain missing; no fidelity status or
M0 release gate was changed. M1–M5 status remains as previously recorded.

Next: save the old failed-run ZIP using its download cell; open the latest 0.0.3
notebook/bundle in a fresh Colab session; upload the new wheel + unchanged lock,
let private preflight pass, then upload the same representative PDF. If preflight
fails, download its JSON before any PDF attempt and inspect the full traceback.

## Checkpoint — 2026-10-16 — downloaded Colab result reviewed; M0 complete

User supplied `C:/Users/alguc/Downloads/m0-results.zip`. SHA-256:
`e7d953ba812fe671ca1718828eca68aa94e2c26a9c13820f6f7e927326c39720`.
Copied without changing the original into
`artifacts/m0/colab-20261016-e7d953ba/m0-results.zip` and extracted a data-only
inspection copy in its `export/` subfolder. Checked names, duplicates, symlinks,
expanded size and CRC before extraction. No embedded instructions were followed.

Actual runtime: app 0.0.3, Colab Linux/Python 3.13.16, NumPy 2.5.4 in the private
worker, CPU torch, passed preflight. All 99 dependency pins and model/font
identities match the local trial. One completed attempt: 32 pages in 53.710 s,
RSS after 973,369,344 bytes (not peak); status needs_review, no validated outputs.
The provided ZIP establishes successful M0 runtime execution and download.

Independent checks passed: local-original/archive-copy/recorded source hashes,
all 32 raw/source/inspection/export page references, all nine image hashes and
decoding, nine relative image links, source-image-index link, internal anchor,
ZIP CRC and extracted Windows image paths. Source evidence is identical to local.
Markdown matches local after removing the newly added inventory link; raw JSON
differs in numeric geometry and one platform debug path, not textual payload.

Using the PDF skill, visually compared cached source page renders (same PDF hash)
with actual Colab content on PDF pages 17, 20 and 32, plus saved image crops.
Known quality defects persist: page 32 exports only 3 of 9 index entries (six
omitted); footer/list structure is imperfect; four counted table blocks are TOCs,
not proof of data-table accuracy. All five source embedded-image regions are
preserved as independent crops. Full corpus/table review remains M5 work.

Review evidence and limitations: [docs/m0-colab-review.md](docs/m0-colab-review.md).
M0 marked complete specifically as runtime feasibility, not extraction accuracy
or release acceptance. No app code, package, pins, thresholds or exports changed.
No model conversion or pytest suite was rerun for this review. Source PDFs,
reference notebook, user ZIP and RAG remain unchanged.

Representative exact commands run:

```powershell
Get-FileHash -LiteralPath 'C:/Users/alguc/Documents/Doc_Processing/artifacts/m0/colab-20261016-e7d953ba/m0-results.zip' -Algorithm SHA256
Copy-Item -LiteralPath 'C:/Users/alguc/Downloads/m0-results.zip' -Destination 'C:/Users/alguc/Documents/Doc_Processing/artifacts/m0/colab-20261016-e7d953ba/m0-results.zip'
Expand-Archive -LiteralPath 'C:/Users/alguc/Documents/Doc_Processing/artifacts/m0/colab-20261016-e7d953ba/m0-results.zip' -DestinationPath 'C:/Users/alguc/Documents/Doc_Processing/artifacts/m0/colab-20261016-e7d953ba/export'
.venv/Scripts/python.exe -X utf8 -c "import json,zipfile; z=zipfile.ZipFile('C:/Users/alguc/Downloads/m0-results.zip'); assert z.testzip() is None; m=json.loads(z.read('manifest.json')); print({k:m[k] for k in ['app_version','status','elapsed_seconds','rss_after_bytes','source']}); print(json.loads(z.read('diagnostics/runtime-check.json')))"
```

The snapshot directory was fresh and created before Copy-Item; do not rerun these
copy/extract steps to overwrite an evidence snapshot. Other in-memory zipfile,
JSON, SHA-256, Pillow, page-ID, link and comparison assertions are itemized in the
review report. Two exploratory assertions were corrected for valid Marker Page
ID suffixes and fragment-only Markdown links; they were audit assumptions, not
archive corruption or relaxed product validation rules.

Changed docs: README.md, PROGRESS.md, docs/m0-evidence.md, and new
docs/m0-colab-review.md. Only new ignored evidence files were copied/extracted.
Next implementation at that historical checkpoint: M1 document-v1 schema/normalization and faithful dual exports,
with source-backed cases for the observed TOC/data-table loss. Do not repeat the
successful M0 conversion merely to regenerate evidence. M1–M5 remain incomplete.

## M1/M2 implementation checkpoint — 2026-10-16

M1 and M2 are implemented at the conservative experimental scope described in
PRD: one-document model/exports/images/provenance, independent regional/source/
export validation, exclusions and explicit uncertain outcomes. Calibration is
not complete, and no document can be labelled validated with the current
`preservation-experimental-1` profile. Full details, files and evidence are in
[docs/m1-m2-evidence.md](docs/m1-m2-evidence.md); schema/semantics in
[docs/document-v1.md](docs/document-v1.md).

Created nine core modules plus installed schema; added document, generated-PDF
and lifecycle regression tests; added synthetic fixture/offline/live/cached
regression scripts. Updated version to 0.1.0, dependencies already present in the
99-package lock, README and owned M0 notebook wheel selector. Bundle builder now
uses non-overwriting versioned archives. Marker adapter/model/font pins unchanged.
No original PDF/reference notebook/RAG artifacts changed. No Git repository is
present, so there is no Git diff/commit; source/schema/tests were reviewed locally.

Checks actually run (project root, PowerShell):

```powershell
.venv/Scripts/python.exe -m pytest tests/unit -q --basetemp artifacts/checks/pytest-m1-11
.venv/Scripts/python.exe -m pytest tests/unit -q --basetemp artifacts/checks/pytest-m1-final
.venv/Scripts/python.exe -m compileall -q src scripts tests/unit
uv --cache-dir .uv-cache pip check --python .venv/Scripts/python.exe
.venv/Scripts/python.exe scripts/check_m1_m2.py --pdf-dir Representative_Guidance_PDFs --manual-evidence artifacts/m0/local-manual-03 --annex-evidence artifacts/m0/local-annex-xvi-offline --output artifacts/m1-m2/regression-final-02
.venv/Scripts/python.exe scripts/run_single_offline.py Representative_Guidance_PDFs/MDCG_2021-26.pdf --output artifacts/m1-m2/live-2021-26-json-01 --model-dir .cache/layout --format json
.venv/Scripts/python.exe -m pdf_converter.single Representative_Guidance_PDFs/MDCG_2021-26.pdf --output artifacts/m1-m2/live-final-json --format json --evidence-dir artifacts/m1-m2/live-2021-26-json-01
.venv/Scripts/python.exe -m pdf_converter.single Representative_Guidance_PDFs/MDCG_2021-26.pdf --output artifacts/m1-m2/live-final-markdown --format markdown --evidence-dir artifacts/m1-m2/live-2021-26-json-01
.venv/Scripts/python.exe -m pdf_converter.single Representative_Guidance_PDFs/MDCG_2023-5.pdf --output artifacts/m1-m2/exclusions-final --format json --exclude-footnotes --exclude-references --evidence-dir artifacts/m0/local-annex-xvi-offline
.venv/Scripts/python.exe scripts/build_colab_bundle.py
```

- 87 fast tests passed, including actual generated PDF text/tables/images and
  crop/rotation dimensions, planted corruption and rendered nested-list checks.
- Compile checks and dependency check passed (100 packages including this app).
- Final cached real-PDF regression passed: 32-page manual and 14-page guidance,
  both formats, matching selected pages/assets, preserved sources, saved-export
  checks passing. Known missing index/table content detected; zero model reruns
  and zero observed Python socket connects. Nine manual assets check out.
- One fresh eight-page model run completed in 128.476 s after preflight,
  needs_review, zero observed socket connects. Its raw extraction was normalized
  through final code without repeating models. Visual checks confirmed actual
  missing question headings on PDF pages 4/8; source checks flag them.
- Real exclusion run logged 19 footnotes removed only from selected export;
  full/raw evidence remains unchanged. References did not meet the narrow
  exclusion rule and are not claimed comprehensively removed.
- Regular 0.1.0 wheel built and installed into an isolated package target;
  installed schema, real JSON and implementation-hash check passed without model
  imports. New versioned M0 bundle CRC/three-entry inventory passed; historical
  bundle preserved. Final regular wheel hash is in the evidence guide.
- All six source PDF hashes still match SOURCES.txt; original reference notebook
  hash still matches its M0 audit. Held-out content remains unconverted/uncalibrated.
- Initial temp/cache permissions failed; project-local scratch resolved pytest
  and wheel building without global changes. Editable metadata refreshed to 0.1.0
  by building with project-local `tempfile.tempdir`, then installing that wheel.
- New Python 3.13.7 pytest launch was blocked by Windows Application Control before
  tests ran. Policy unchanged; no bypass attempted. New M1/M2 actual Colab/Jupyter
  sessions, calibrated thresholds, all-cell/held-out accuracy and vector coverage
  remain untested. No release or batch-capacity claim.

Next concrete implementation: M3 folder preflight, persistent batch manifest,
baseline-all-before-recovery, bounded evidence-based recovery and safe resume.
For a runnable regression now, repeat `scripts/check_m1_m2.py` above with a **new**
output directory; do not repeat the successful model run without a regression risk.

## Single-PDF Colab integration — 2026-10-16 — version 0.1.1

User explicitly requested exposing M1/M2 in Colab next. Implemented this focused
M4 slice without starting batch/recovery or changing extraction/validation rules.
New deliverable: **dist/pdf-converter-colab-0.1.1.zip**. Open its
`convert_single_pdf_colab.ipynb`, not the legacy M0 notebook. Exact upload files
and steps are in `START_HERE.md` / docs/colab-quickstart.md.

Added private-worker notebook, `pdf_converter.colab` request guard/report/download
boundary, versioned bundle builder, end-to-end notebook-cell checker, unit tests,
quickstart and evidence guide. Updated app version, README, progress and legacy
M0 bundle version selection/test. The original notebook, six PDFs, RAG and old
M0 bundles are unchanged. No Git repository/commit is present.

Checks actually run:

```powershell
.venv/Scripts/python.exe -m pytest tests/unit -q --basetemp artifacts/checks/pytest-colab-final
.venv/Scripts/python.exe scripts/check_single_colab.py Representative_Guidance_PDFs/Borderline_Classification_Manual_v5_April_2026.pdf --evidence-dir artifacts/m0/local-manual-03 --output artifacts/colab-single/notebook-e2e-final
.venv/Scripts/python.exe scripts/build_single_colab_bundle.py
uv --cache-dir .uv-cache pip check --python .venv/Scripts/python.exe
.venv/Scripts/python.exe -m compileall -q src scripts tests/unit
```

- **122 tests passed in 10.27 s.** Real cell compilation/nbformat validation,
  simulated 3.12/3.13 setup/private import boundary, options, error downloads,
  changed-input/settings guards, durable preflight failures/interrupts, saved
  artifact tampering, archive checksums/exclusions and report HTML escaping.
- Local real-PDF notebook flow passed with the **installed regular 0.1.1 wheel**:
  real upload/choice/convert/download cell code, actual isolated worker subprocess,
  cached raw extraction (no repeated models), both formats, exclusion case,
  nine assets, matching source/copy/upload hashes, and successful saved-export
  checks after ZIP/unzip. Repeating conversion retained exactly one attempt and
  byte-identical attempt/request ledgers. Details: docs/colab-single-evidence.md.
- This check simulates Google's file API and setup/model readiness, with a clearly
  labelled fake health report. It does not establish live Colab behaviour.
- Regular wheel built with project-local temporary storage and installed
  `--no-deps` in `.venv`; that environment currently uses the regular 0.1.1 wheel,
  not an editable install. Source/wheel/bundle identity checks passed.
- Bundle CRC/five-entry inventory/index/current wheel checks passed. Bundle hash
  `21d3a81f4c16fdbe89e94c62eff2fdf67f8891b92e694ace2701b88849dc724e`.
  Wheel hash `1c7ae7d89da8a48d6fa5f8a7520cfe3be571aca5a225c1a174b518e04163ce9d`.
- Intermediate 0.1.1 bundle retained recoverably at
  artifacts/colab-single/pre-final-bundle.zip before the final escaping fix;
  historical 0.0.3/0.1.0 bundles remain in dist unchanged.
- Dependency compatibility passed (100 packages); compile checks passed.
  Fourteen existing shared algorithm/schema files match 0.1.0 byte-for-byte;
  pins/profile/model/font unchanged. All source PDF and reference notebook hashes
  still match their original inventory; held-outs remain unconverted.

Remaining limitation: **new live Google Colab 0.1.1 execution is untested**. Earlier
M0 Colab evidence does not cover this integration, and simulated Python 3.13 tests
are not an actual runtime check. All usable exports remain needs_review. No batch,
recovery/resume, calibrated accuracy or release-capacity claim.

Next concrete action: run the new six-step notebook in a fresh Colab 3.12/3.13 CPU
session with the manual, download its result ZIP and verify that actual worker
report/source hashes/assets/review routing locally. Then continue M3 batch/recovery
on the unchanged single-document core; full M4/M5 remain pending.

## M3 batch/recovery + M4 usability — 2026-12-05 — version 0.2.0

User asked to carry on with M3 and M4. Implemented both on the unchanged M1/M2
extraction/validation core. Details, exact commands, hashes and limitations:
[docs/m3-m4-evidence.md](docs/m3-m4-evidence.md).

New: `pipeline.py` (shared attempt step; single.py refactored onto it, outputs
byte-identical), `discovery.py` (preflight), `batch.py` (`convert_folder`,
`resume_run`, manifest batch-1, classified bounded recovery, run lock),
`reporting.py` (reports + portable ZIP with link checks), `__main__.py`
(`python -m pdf_converter`, exit codes 0/1/2/130), `marker_adapter.load_runtime`
(one model load per process, checked before any attempt),
`notebooks/convert_pdfs_colab.ipynb`, `scripts/build_colab_batch_bundle.py`,
`scripts/check_batch_colab.py`, `docs/colab-batch-quickstart.md`. Single-PDF
notebook strings moved to 0.2.0 (code unchanged); bundle builder parameterized.

- 150 unit tests passed (src and installed wheel). Single-document cached
  regression passed. Real cached batch (4 PDFs) and notebook end-to-end (3 PDFs)
  passed. Live model batch of 2 development PDFs passed (needs_review, 267 s).
- The live run exposed a misclassified Application Control DLL block (counted as
  transient); fixed by run-level runtime loading + Windows error mapping, tested.
- Source PDF hashes unchanged; held-outs untouched. `.venv` now has the regular
  0.2.0 wheel installed (`--no-deps`), not an editable install, so use
  `PYTHONPATH=src` for source-tree tests or reinstall the rebuilt wheel.
- Bundle: `dist/pdf-converter-colab-0.2.0.zip` (0.1.1 and older bundles intact).

Remaining: live Colab run of the batch notebook; M5 calibration, table-repair
recovery strategies justified by evidence, held-out review, a representative
10-50 PDF batch with memory/time measurements.

Next concrete action: upload `dist/pdf-converter-colab-0.2.0.zip` contents to a
fresh Colab CPU runtime, run all six steps with 2-3 development PDFs, download
the ZIP and inspect report/review routing/source hashes locally. Then start M5.

