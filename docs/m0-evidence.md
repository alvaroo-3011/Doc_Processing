# M0 feasibility evidence — updated 2026-10-16

This is an experimental local extraction checkpoint, not release acceptance.
The engine runs locally and in actual Colab. The downloaded Colab result has now
been inspected: [Colab review](m0-colab-review.md). M0 runtime feasibility is
complete; known content loss prevents validated status. Earlier dated trials
below retain their historical limitations.

## Runtime follow-up: package 0.0.2

The user subsequently reached the original notebook's 3.12-only guard on Colab
Python 3.13.16. The notebook and package metadata now accept Python 3.12/3.13;
the updated bundle consistently selects the 0.0.2 wheel. All dependency/model
pins and extraction settings are unchanged. The lock resolves with binary
packages for Linux/Python 3.13, and all 99 dependencies plus the new wheel install
into isolated local Windows/Python 3.13.7. Dependency checks pass. All 21 tests
pass on 3.12.10 and 3.13.7, including executing the setup cell with a mocked
3.13.16 kernel and checking that it requests the matching wheel.

A separate standalone model-import check encountered Windows Application Control
blocking a scikit-learn DLL. No policy was changed. The actual offline real-PDF
process nevertheless completed on 3.13.7: 14 pages, 11 tables, 363.381 seconds
including first imports, RSS after 688,340,992 bytes, all source/page checks
matching, zero socket connections. Raw JSON is structurally identical and saved
Markdown byte-identical to the earlier 3.12 run. The reason the separate import
checker was blocked is not established. Pillow PNG round-trip and torch CPU
operations also passed separately.

The same known table defects persist and the result remains needs_review.
Actual Colab 3.13.16 conversion is still unverified; see PROGRESS.md's follow-up
for exact commands. Historical results below refer to package 0.0.1 / Python
3.12 unless explicitly stated otherwise.

## Colab NumPy failure and worker isolation: package 0.0.3 (2026-10-16)

The user reports a failed conversion manifest: ImportError importing `_slice`
from `numpy._core.umath` under Colab's `/usr/local/lib/python3.13/dist-packages`.
A later execution raises FileExistsError on the already-created `result` folder
and prints that earlier manifest. The directory collision is a second error,
not evidence of another extraction attempt. Exact NumPy/downstream versions and
the complete first import traceback were not supplied. A stale/mixed shared
installation is plausible, not proven.

The previous notebook installed the entire stack into the kernel environment.
Version 0.0.3 changes only that entry workflow and adds an explicit preflight:
private uv bootstrap target, new venv with the same pins, fresh `python -I`
workers for imports/setup/conversion. Colab retains upload/download duties and
never imports the core. Preflight records versions, module paths, isolation and
full import errors before a PDF is uploaded. It imports Marker/scikit-learn and
exercises NumPy/SciPy/torch, without downloading or loading extraction models.

Repeating the conversion cell reads a matching prior manifest without another
conversion. Missing manifests and changed input identities stop with a direct
explanation. The download cell can export preflight failure evidence and excludes
models/environments. No artifacts are deleted or replaced to clear the collision.

Local checks: 31 tests pass on Python 3.12.10; tests exercise the actual notebook
cells, a poisoned kernel import hook, saved failure reruns, input identity checks,
and preflight-only ZIP contents. Real private uv 0.8.14 bootstrap/venv creation
and dependency compatibility checks passed. On isolated Python 3.13.7, a parent
PYTHONPATH fixture reproduces the `_slice` error without `-I`; the actual private
worker preflight passes with `-I`, importing NumPy 2.5.4 from its venv and the real
Marker stack. This simulates parent-path contamination; it does not reproduce
or conclusively diagnose the user's exact Colab installation.

No extraction algorithm, dependency pin, model byte, validation rule or original
PDF changed. Cached real-PDF comparisons remain evidence for the unchanged core;
no new model conversion was run for this notebook-entry fix. Actual 0.0.3 Colab
conversion/upload/download still needs runtime evidence.

Primary behavior references: [NumPy import troubleshooting](https://numpy.org/doc/stable/user/troubleshooting-importerror.html),
[uv environments](https://docs.astral.sh/uv/pip/environments/).

## Environment and implementation

Windows / CPython 3.12.10; 8,474,308,608 bytes physical RAM reported by psutil.
CPU is explicitly selected. The installed torch build is 2.14.1+cpu and
torchvision 0.29.1+cpu. Marker 2.0.0, Surya 0.22.1, transformers 5.19.0,
pdftext 0.7.1, pdfplumber 0.11.9, Pillow 10.4.0. Every installed dependency is
pinned in `requirements-cpu.lock`; each run also records its actual environment.
The full lock and final wheel were installed offline from cached packages into
a second fresh local environment. All 16 fast tests passed there (3.38 s), and
`uv pip check` found all 100 installed distributions compatible. This proves
local package reproducibility; no second model extraction was needed.

The narrow adapter uses Marker's `PdfConverter.build_document` once, then its
JSON and Markdown renderers. HTML tables are retained rather than flattening
merged cells into Markdown syntax. Headers, footers, footnotes and references
remain enabled. Raw upstream JSON is diagnostics, not the future public schema.

Surya 0.22.1's FastLayoutPredictor normally uses a persistent local HTTP helper.
For the sequential standalone core, `_LocalFastLayout` calls Surya's own pinned
`load_detector`, `detect`, `build_layout_result`, and `OrderPredictor` in process.
It preserves the requested learned-order behavior on pages without pdftext lines.
All inference service autostarts are disabled; configured endpoints are rejected.
This version-specific bridge needs regression coverage when upgrading upstream.

Model: `datalab-to/surya_layout2` revision
`0aee81d5fd9275c0582e545bf3a56944b1e75679`, including layout and reading-order
weights. Setup records all four model-file checksums in `.cache/layout/identity.json`
and the manifests. The GoNotoCurrent font comes from official release v7.0,
SHA-256 `882afbab965608c2d2bc627fd8016b962aa5a6be2d358f9de24a7b5967c5632e`.
The original Marker artifact URL returned HTTP 403; the official font release
download succeeded. All model/font downloads are setup operations.

Primary API references: [Marker v2.0.0](https://github.com/datalab-to/marker/tree/v2.0.0),
[Surya v0.22.1](https://github.com/datalab-to/surya/tree/v0.22.1),
[layout model revision](https://huggingface.co/datalab-to/surya_layout2/tree/0aee81d5fd9275c0582e545bf3a56944b1e75679),
[GoNoto v7.0](https://github.com/satbyy/go-noto-universal/releases/tag/v7.0).
Model/font licences remain upstream licences; no commercial permission is implied.

## Reference inputs

All six hashes and page counts match `Representative_Guidance_PDFs/SOURCES.txt`.
The set has 148 pages total, sizes 212,653–1,086,327 bytes.

| PDF | Pages | Use |
| --- | --- | --- |
| Borderline_Classification_Manual_v5_April_2026.pdf | 32 | Local M0 extraction, text/TOC/images |
| MDCG_2021-24_rev1.pdf | 59 | Development inventory only; no Marker extraction |
| MDCG_2021-26.pdf | 8 | Development inventory only; no Marker extraction |
| MDCG_2023-5.pdf | 14 | Local M0 extraction, true data tables, offline check |
| MDCG_2022-5_rev1.pdf | 28 | Held out: hash/page count only |
| MDCG_2021-13_rev1.pdf | 7 | Held out: hash/page count only |

The reference notebook was read without execution and left unchanged. Its 36 cells
and SHA-256 match the architectural audit. Reused concepts: separated raw saving
and independent candidate gathering. Rejected algorithms: four shadowing table
replacement functions, vertical/count matching, presumed headers, destructive
cell whitespace/None normalization, and page-wide token overlap as acceptance.

## Actual local runs

| Evidence directory under `artifacts/m0/` | Outcome | Details |
| --- | --- | --- |
| `local-manual/` | Initialization failed | Missing font triggered sandbox DNS error; 46.337 s; source unchanged |
| `local-manual-02/` | Adapter failed | Textless page requested the reading-order head; 37.489 s; source unchanged |
| `local-manual-03/` | needs_review | 32 pages, 53.575 s, RSS after 593,498,112 bytes |
| `local-annex-xvi-offline/` | needs_review | 14 pages, 73.500 s, RSS after 579,502,080 bytes; socket attempts `[]` |

These are development feasibility trials, not the M3 batch/retry implementation.
The manual was attempted three times total; failed setup downloads did not start
additional document conversions. No identical strategy was blindly retried.
Timing includes imports/model initialization and artifact work, excludes source
preflight and downloads, and is not a batch-throughput benchmark. RSS is an
end-of-run observation, not peak RAM or a guarantee for 10–50 PDFs. Different
permission contexts/import cache states also prevent comparing these timings.

Both completed probes have exact 1-based page-marker sequences and matching
source/copy SHA-256 checks. The manual hash is
`bbd84361e46646bd49cfb1692d2dda8d09190de9f1186902bbec401ef0a907ef`;
the Annex XVI guidance hash is
`aa300d63738815955a7d3e32b4cb6cc7ab63530827ad3cad562f97ea4d2fcd36`.

The offline run instrumented `socket.socket.connect` to reject every connection;
the observed attempted-address list was empty. It used the same `run_probe` and
adapter. `scripts/run_m0_offline.py` supplies the reusable equivalent of that
inline diagnostic harness. This is Python-level evidence, not a packet capture.

## Inspection findings (blocking, no validated outputs)

Rendered source pages were compared with actual raw JSON and the saved Markdown.
Source renderings are in each completed probe's `diagnostics/visual/` folder.
The PDF skill guided this visual comparison; pypdfium2 rendered the pages and
pdfplumber rendered independent embedded-image regions.

- Manual: text on PDF page 17 retains the sampled paragraphs and two list items,
  including numeric/subscript content. The footer appears early in the reading
  order. This is a sample, not an all-page text accuracy result.
- Manual: Marker processes four TableOfContents blocks (PDF pages 3, 4, 31, 32),
  not ordinary data tables. Several columns/row associations are wrong. On page
  32 the actual export omits index entries visible in the source (e.g. the rescue
  bag, root canal and saline entries). Known content loss blocks acceptance.
- Manual: Marker emits four image crops: a whole-page picture on page 2 and
  small badges on pages 20, 23, 28. Source embedded-image regions are on pages
  20, 21, 22, 23, 28. Marker misses two badges. All five source regions were
  subsequently preserved as PNG page crops with page/bbox/checksum provenance in
  `review/source-images.md` and `diagnostics/source-image-supplement.json`.
  The actual page-21 crop and page-20 Marker crop were viewed. These are visual
  crops, not lossless recovery of original streams, and do not prove vector figure
  coverage. The current shared probe includes this independent capture directly.
- Manual: pdfplumber finds six line-based candidates on pages 16–20, including
  regions that are prose/text boxes. This is not six confirmed source tables.
- Annex XVI: Marker and pdfplumber each find 11 tables, on PDF pages 7–14.
  Visual inspection of page 8 shows dropped lines within cells: the first table
  loses the radiofrequency continuation and final purpose sentence; the second
  loses text from the hair-transplant example and its exclusion reason. On page
  14 a 3-column source table becomes 4 columns and loses multiple cell lines.
  Equal counts demonstrably do not establish fidelity.
- Annex XVI: page-8 footnotes 14–17 are present in the actual output, including
  wavelength/frequency ranges. Footnote/reference preservation is still untested
  across the full corpus; no optional exclusion implementation exists yet.

All drafts stay under `review/` with an UNVERIFIED opening notice. There is no
`outputs/` directory, independent v1 schema, calibrated validation claim, or
automatic table repair. Do not feed these drafts to a production corpus as
validated material. The known bad table/TOC outputs are useful M1/M2 regressions.

## Original Colab preparation (historical) and remaining evidence

The CPU lock resolves for Linux x86_64/Python 3.12. The notebook validates against
nbformat and its code cells compile. It uploads an installable wheel + lock,
downloads setup resources, accepts a session PDF, calls the same core, and offers
a results ZIP without Drive integration. A kernel restart after dependency setup
is explicit to avoid Colab's preloaded package state.

That original session had no executing Colab runtime, so these setup checks did
not establish Colab success. The subsequent 0.0.3 user run on 16 October supplies
that missing evidence: 32 pages on Python 3.13.16, an intact downloaded ZIP,
matching source and assets, and a passed private-worker preflight. Its precise
checks, fidelity defects and limits are in the linked Colab review. A full local
Jupyter run, representative batch capacity and comprehensive fidelity evaluation
remain untested.

Next: M1's versioned document model/export contract and fixtures for the observed
losses; M2 must block those losses before anything can be labelled validated.
