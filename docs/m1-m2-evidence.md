# M1/M2 implementation checkpoint — 16 October 2026

Version 0.1.0 implements the PRD's single-document and validation deliverables.
This completes the **experimental implementation** of M1/M2, not calibration,
held-out evaluation or release acceptance. Every current usable export remains
`needs_review`; no threshold has been relaxed to make a document pass.

## Changes

- Installed document-v1 JSON schema and independent block/page/cell/image model.
- Separate configuration/profile, source collection, normalization, table checks,
  document validation, export selection/rendering and single-document lifecycle.
- Shared `convert_document(...)` API and focused development command. Fresh output
  required; no prompts, hidden retries, batch scheduler or resume.
- Both formats preserve the selected content/provenance; tables use inert HTML
  without inventing headers. List-bearing Markdown pages use HTML islands because
  standalone block comments were found to break rendered Markdown list nesting.
- Embedded source-image crops supplement Marker assets. Explicit group captions,
  internal anchors, relative image links and export-only exclusion logs survive.
- Source/page/ID/grid/image/source-token/region/column/cell/export checks. Table
  matching requires mutual unique geometry, not counts/order. Raw candidates stay
  intact; automatic replacement and cross-page merging are not implemented.
- Versioned experimental profile and full implementation-file fingerprints;
  source/model/font/environment identities, atomic files and staged review package.
- Explicit reuse of source-bound M0/single evidence avoids needless model reruns.
  New cache inventories reject changed raw/processing/image evidence. Historical
  M0 raw authenticity is not provable; reuse records that limitation.

Canonical schema is packaged under `pdf_converter/schemas/`, rather than a
root-only schema that would disappear from an installed wheel. See
[document-v1.md](document-v1.md) for the contract and exclusion rules.

Changed files: `pyproject.toml`, package version/storage helpers, new
`config.py`, `models.py`, `html_tools.py`, `normalize.py`, `tables.py`,
`validation.py`, `exporters.py`, `source.py`, `single.py`, installed schema;
new document/source-PDF/lifecycle tests and synthetic/offline/regression scripts;
README/PROGRESS and this contract/evidence guide. The owned M0 notebook's wheel
selector was updated to 0.1.0; its workflow remains the M0 probe. Bundle builds
now use versioned filenames and refuse to replace existing archives.

## Checks actually run

Windows CPython 3.12.10, existing isolated locked CPU environment. All 99
third-party pins and the M0 Marker/model/font combination remain unchanged.
`jsonschema==4.26.0` is now an explicit application dependency and
`markdown-it-py==4.2.0` an explicit test dependency; both already existed in the
lock. No global environment or security policy was changed.

### Fast and synthetic checks

```powershell
.venv/Scripts/python.exe -m pytest tests/unit -q --basetemp artifacts/checks/pytest-m1-11
```

Result: **87 passed in 7.05 seconds**. Tests remain free of heavy model imports and
downloads. They cover Unicode/rich text, deterministic IDs, parent aggregation,
unknown content, headings and rendered nested lists, page losses, source regions,
missing signs/units, equal-count wrong regions, competing candidates, swapped
columns/rows, cell loss, one-row/headerless/merged grids, unsupported header
assertions, occupancy corruption, both-format tampering, image bytes/links,
caption associations, footnote anchors/exclusion, ambiguous references,
source preservation, single-cycle failures/interrupts, and cache identity/tamper.

Final rerun used `--basetemp artifacts/checks/pytest-m1-final` and passed all 87
tests again. `python -m compileall -q src scripts tests/unit` passed. The current
core fingerprint matches the final real-PDF regression and installed wheel.

A Python 3.13.7 fast-test attempt was made with:

```powershell
.venv-py313/Scripts/python.exe -m pytest tests/unit -q --basetemp artifacts/checks/pytest-m1-py313
```

Windows Application Control blocked the interpreter launch before tests ran.
No tests passed on that attempt, no policy was changed, and no alternative
launch was used to bypass it. M0's earlier 3.13 evidence does not establish the
new M1/M2 suite on 3.13. Actual M1/M2 Colab remains untested as well.

The five-page generated digital PDF has known dose text, headerless 2x2 table,
footnote and image on ordinary/cropped/90/180/270-degree pages. Actual pdfplumber
evidence and PDFium dimensions agree; visible word bounds and all five image crops
check out. A planted missing cell unit, omitted pages and unsaved images are
detected independently of Marker. Source pages 1 and 3 were visually inspected.

### Actual model run

```powershell
.venv/Scripts/python.exe scripts/run_single_offline.py Representative_Guidance_PDFs/MDCG_2021-26.pdf --output artifacts/m1-m2/live-2021-26-json-01 --model-dir .cache/layout --format json
```

Eight original pages, **128.476 seconds after source preflight**, one model
extraction, `needs_review`, zero observed Python socket connection attempts.
This is not OS packet capture, a peak-memory measurement or a capacity claim.
Setup/model downloads occurred earlier, separately. Raw extraction was retained.

This initial development run preceded final schema/renderer refinements. Its raw
extraction was reused, **not rerun**, through the final core into
`artifacts/m1-m2/live-final-json` and `live-final-markdown`; both saved-export
checks pass. The initial environment file honestly records the older editable
distribution metadata (0.0.1) while source code reports 0.1.0. Local editable
metadata was subsequently refreshed to 0.1.0; package/import checks below use the
final build. The pinned extraction adapter/dependencies did not change.

Source PDF pages 4 and 8 were rendered and inspected against actual JSON text.
Missing question headings are real: `Question 4` and `Question 13` are absent
from extraction and present in source; new source checks flag them. Some other
flags are bullet/quote/encoding/tokenization differences, not independently
confirmed material loss. Source headings/list formatting are not repaired by
inventing content.

### Real-PDF cross-format regression

```powershell
.venv/Scripts/python.exe scripts/check_m1_m2.py --pdf-dir Representative_Guidance_PDFs --manual-evidence artifacts/m0/local-manual-03 --annex-evidence artifacts/m0/local-annex-xvi-offline --output artifacts/m1-m2/regression-final-02
```

`audit.json`: passed. **No model extractions and zero observed socket connects.**
Fresh independent source evidence, two actual development PDFs, both formats:

| PDF | Original pages | Assets/export | Source + saved export + format parity | Outcome |
| --- | --- | --- | --- | --- |
| Borderline Classification Manual | 32 | 9 | Passed | needs_review |
| MDCG 2023-5 | 14 | 0 | Passed | needs_review |

The manual's nine assets include four Marker renderings and all five independently
rendered embedded-image regions. Hashes, decoding, original-page associations and
actual saved links are checked; no vector-coverage claim follows.

The manual's six missing page-32 index entries are caught by page **and** table-
region text checks. Its four TOC regions have no independent line-table matches;
they stay unresolved rather than being equated with unrelated text boxes.

All eleven Annex XVI table regions match spatially, but all eleven grid comparisons
disagree and there are 28 column-content findings. Material dropped text on pages
8 and 14 is detected even though table counts agree. Source pages 8 and the manual's
32 were visually rechecked against actual normalized/exported text. Some other
flags remain unlabelled; these counts are not an accuracy score or eleven proven
corrupt tables.

Both exports have matching normalized pages/assets. Actual saved bytes reparse
correctly; this establishes serialization fidelity, **not source accuracy**.

### Exclusions on a real PDF

```powershell
.venv/Scripts/python.exe -m pdf_converter.single Representative_Guidance_PDFs/MDCG_2023-5.pdf --output artifacts/m1-m2/exclusions-final --format json --exclude-footnotes --exclude-references --evidence-dir artifacts/m0/local-annex-xvi-offline
```

Nineteen confidently labelled lower-page footnotes excluded and logged; full
normalized/source evidence retains them. No bibliography entry met the narrow
reference exclusion rule; reference-classification limits are reported. This does
not claim every possible footnote/reference was identified.

### Packaging and originals

The regular 0.1.0 wheel built successfully with project-local temporary storage.
It was installed `--no-deps` into `artifacts/m1-m2/wheel-installed`, then loaded
using the locked interpreter's `-I` plus that explicit package path. Installed
schema self-validation, real document schema validation and implementation-hash
parity passed, without importing Marker/Surya/torch. This is a packaged-import
smoke check using existing locked dependencies, not a new 99-package clean install.

Regular wheel SHA-256:
`aa854f30485868912ca3f953898e486cbfb4b936b75303a3168c5166f4e6401e`.

Built `dist/m0-colab-bundle-0.1.0.zip`: CRC check passed, with exactly the current
wheel, lock and M0 probe notebook. The old unversioned 0.0.3 bundle is untouched.
This is artifact assembly/checking, not a new actual Colab run.

`uv --cache-dir .uv-cache pip check --python .venv/Scripts/python.exe` passed
(100 installed packages). Source checksum audit confirms **all six original PDFs
and the original reference notebook unchanged**; saved in
`artifacts/m1-m2/source-preservation.json`. Held-outs were not converted or used
for calibration. No RAG project files were accessed or modified.

Initial pytest/build/install attempts hit sandbox temporary/cache permission
errors. Pytest's project-local `--basetemp` and project-local build temporary
storage resolved the checks. An editable wheel built with project-local
`tempfile.tempdir` and was installed into `.venv` with uv; no bypass or global
package change. Early regression also exposed the nested-list rendering bug,
which was fixed and tested against actual CommonMark rendering.

## Remaining limitations / next step

- Uncalibrated thresholds/flags: no validated documents, accuracy rate or release
  readiness. Human all-table review, false-alarm labelling and held-outs remain M5.
- Crop/rotation source geometry is tested, but Marker alignment is not: regional
  matching is disabled there. Printed page labels remain unset.
- No automatic table repair, missing-text reconstruction, OCR or guessed spans/
  headers/continuation merges. Captions not explicitly grouped remain unknown.
- Vector figures, formula interpretation, broad language coverage and 10–50 file
  capacity are unproven. M1/M2 has not been rerun in actual Colab/local Jupyter.
- Batch discovery, failure isolation across siblings, three-pass scheduling,
  retries/resume, successful-output promotion and complete CLI/notebook UX are
  M3/M4 work, not silently supplied by the single-document manifest.

Next concrete implementation: M3's deterministic folder preflight and persistent
batch ledger, then baseline-all-before-recovery scheduling with at most three
attempts including interruption/resume, using this same single-document core.
