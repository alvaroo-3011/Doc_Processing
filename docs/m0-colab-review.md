# Colab result review — 16 October 2026

M0 runtime feasibility is demonstrated locally and in Colab. The supplied result
is an unverified draft with known content loss, not a validated conversion or a
release-ready product. No extraction code, pins, thresholds, or results were
changed during this review.

## Evidence received

- Original archive: `C:/Users/alguc/Downloads/m0-results.zip`, 655,742 bytes.
- SHA-256: `e7d953ba812fe671ca1718828eca68aa94e2c26a9c13820f6f7e927326c39720`.
- Preserved snapshot: `artifacts/m0/colab-20261016-e7d953ba/m0-results.zip`.
- Extracted inspection copy: `artifacts/m0/colab-20261016-e7d953ba/export/`.
- 17 entries; 1,422,149 bytes expanded. ZIP CRC verification passes. Paths have
  no traversal/absolute/Windows-drive entries, duplicates, or symlink entries.
  Archive data was never treated as executable code or agent instructions.

## What ran successfully

The manifest records app 0.0.3, Linux x86_64/glibc 2.39, Python 3.13.16, CPU torch
2.14.1+cpu, Marker 2.0.0, Surya 0.22.1, and NumPy 2.5.4. All 99 dependency pins
match `requirements-cpu.lock` after distribution-name normalization. The model
revision, four model-file hashes, and font hash match the tested local identity.

Worker preflight reports `passed`, isolated mode enabled, and NumPy loaded from
the private worker's `lib/python3.13/site-packages`. The previous `_slice` import
failure did not occur in this run. This supports the isolation fix; it does not
conclusively reconstruct the cause of the earlier shared-environment failure.

The manual completed one recorded attempt, finishing as `needs_review`:

| Observation | Actual evidence |
| --- | --- |
| Document | Borderline_Classification_Manual_v5_April_2026.pdf |
| PDF pages | 32 |
| Extraction/artifact elapsed time | 53.710 seconds; excludes preflight/download setup |
| RSS after conversion | 973,369,344 bytes (about 928 MiB); not peak memory |
| Runtime-reported physical RAM | 13,605,830,656 bytes; not a capacity guarantee |
| Attempt count | 1, terminal needs_review |
| Export routing | UNVERIFIED Markdown and source/images under review/; no outputs/ |

The user's downloaded ZIP and its readable artifacts provide the previously
missing evidence of a session upload, core invocation, download, and local ZIP
inspection. This is one smoke test, not batch acceptance or a complete notebook
execution trace. Fresh-kernel order, optional rerun paths, and broader Colab
capacity are not independently established by the archive alone.

## Independent artifact checks

- The archived source PDF, manifest source hash, recorded post-run hash and local
  representative original all match SHA-256
  `bbd84361e46646bd49cfb1692d2dda8d09190de9f1186902bbec401ef0a907ef`.
- Raw Marker page IDs, source evidence pages, inspection pages, and actual
  Markdown markers each account for PDF pages 1–32 in sequence. Raw Page IDs may
  also contain a block suffix; it is not a printed page label.
- Four Markdown image links and five independent source-image links resolve
  inside the extracted ZIP. All nine image files decode and match their recorded
  SHA-256 values. The link to `source-images.md` and the single extracted
  intra-document anchor resolve as well. External PDF hyperlinks were not opened.
- Source image regions on PDF pages 20, 21, 22, 23 and 28 are all represented in
  the independent inventory. They are rendered page-region crops, not original
  image streams or proof of all vector figure coverage. Marker itself still
  emits only three of those badges plus a whole-page image for page 2.
- Independent source-evidence JSON equals the earlier local source evidence.
  Colab Markdown equals the earlier local draft after removing the subsequently
  added inventory link. Raw JSON is not byte/structure identical: it differs in
  1,258 numeric block-geometry values and one platform-specific debug path.
  All non-geometry/non-debug-path content matches; no cross-platform bitwise
  identity or calibrated geometry tolerance is claimed.

## Fidelity findings

The PDF skill guided visual source comparison. Cached rendered source pages
17, 20 and 32 were viewed; reuse is valid because the archived PDF is byte-identical
to the original used for those renders. Actual Colab draft/page text and saved
image files were inspected, without rerunning models.

- Page 17 retains the sampled paragraphs, two calculation examples, and
  numeric/subscript content. Its page footer is placed early, and the list items
  are flattened together. This sample is not an all-page accuracy claim.
- Page 32 contains nine source index entries, but its actual exported table has
  only three. The six omitted entries concern the rescue bag, root canal,
  saline solution, smartphone application, textile-treatment substance and
  sclerosing-foam system. The page exists; material content within it is lost.
- The four counted Marker table blocks are TableOfContents blocks on PDF pages
  3, 4, 31 and 32. Their first-row/header and column associations remain uncertain.
  Six pdfplumber line candidates on other pages include text boxes/prose; they
  are not six confirmed source data tables. This run does not replace the
  earlier local data-table smoke test on MDCG_2023-5.
- Viewed source-page-21 independent crop and page-20 Marker crop preserve the
  small "New" badge. The whole-page page-2 Marker image is visually blank and
  should not be reported as a recovered meaningful figure.

Known content loss therefore continues to block validated status. Both successful
runtime execution and an intact ZIP are weaker claims than faithful extraction.

## Milestone outcome and next action

M0 feasibility evidence is complete with these documented limitations: one real
PDF was processed locally and in actual Colab with the same pinned core/model,
and its downloaded ZIP was inspected locally. M1–M5 are still pending. No release
acceptance, calibrated validator, batch capacity, or full table accuracy claim.
The archive does not contain network-connection instrumentation; local offline
evidence and disabled LLM configuration must not be described as a Colab packet
capture or direct proof of every runtime connection.

Next implementation: M1's independent document-v1 schema and exports, preserving
source evidence and uncertainty. Retain this page-32 omission and the existing
data-table losses as source-backed regressions for M1/M2. There is no reason to
ask the user to repeat the successful M0 conversion merely to recreate evidence.

## Review operations

Read the manifest, preflight, raw JSON, source evidence and actual Markdown
directly with Python `zipfile`/`json`; normalized dependency names with the standard
`[-_.]+` rule; reparsed output links and table HTML; verified bytes with SHA-256
and image decodability with Pillow. Raw-page parsing used the documented
`/page/<index>[/Page/<block>]` identities, not an assumed literal ID shape.

The original ZIP and PDFs were read-only. After checking ZIP names and symlink
metadata, a fresh project-local evidence directory was created, then Copy-Item
and Expand-Archive made the inspection snapshot. No conversion or pytest run
was performed during this read-only result review; no implementation changed.
