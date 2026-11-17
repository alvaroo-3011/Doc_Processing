# Independent document contract 1.0

Canonical schema: `src/pdf_converter/schemas/document-v1.schema.json`, included
inside the wheel. Load it with `pdf_converter.models.schema()`; validate with
`schema_errors(document)`. This is project-owned JSON, not Marker JSON. Raw
upstream data remains in diagnostics, not the public interchange structure.

## Objects

| Object | Contract |
| --- | --- |
| Root | `schema_version: "1.0"`, full-hash `document_id`, source, processing, export settings/log, quality, pages, assets |
| Source | Original filename, full SHA-256, original PDF page count; no absolute source path |
| Processing | App/engine versions, implementation checksum, model/font identities, versioned profile/settings, selected attempt, relative environment-evidence reference |
| Page | One-based original PDF index, optional printed label, displayed width/height in PDF points, source rotation, ordered blocks |
| Block | Deterministic unique ID, type/order/parent, source spans, inert HTML/plain text, heading/list/table payloads, asset associations, exclusion-classification evidence |
| Source span | Original PDF page index, optional `[left, top, right, bottom]` in displayed top-left PDF points |
| Table | Page-level grid, cells, explicit header assessment, span assessment, candidate IDs; optional continuation ID, no guessed cross-page merge |
| Cell | Zero-based row/column, positive engine-observed spans, Unicode text/inert HTML, optional source span |
| Asset | Unique ID, relative `assets/` path, media type/hash, original page/region, explicit caption associations, capture method |
| Finding | Stable code, severity, stage, page/block references, evidence, readable message |

Block types cover paragraphs, headings, list items/containers, captions, footnotes,
references, figures, tables, headers/footers, equations, code and unknowns. Unknown
types are preserved with a finding. Parent aggregates are suppressed only when
they exactly repeat child content; otherwise uncertainty is recorded. List style
can be unknown; original indentation classes and explicit parent groups are
retained. Printed page labels are currently `null`, not guessed from page text.

Coordinates use the displayed crop's top-left frame. Original media/crop boxes,
rotation and frame metadata stay in source diagnostics. Ordinary unrotated,
uncropped page frames are scaled against the Marker page frame. Synthetic tests
verify source dimensions/word bounds on cropped and 90/180/270-degree pages, but
alignment with Marker's frame is **not** established on those pages: they receive
a blocking finding and cannot participate in regional table matching.

## Tables and images

HTML `th` tags are only engine proposals. Headers default to `unknown`, with no
asserted header rows; the renderer uses `td`, so the first row is not promoted to
a header. HTML spans describe the engine's grid, not verified PDF cell geometry.
Missing grid positions, overlaps, source-null cells, unverified headers/spans,
unmatched candidates and column/cell disagreements remain explicit findings.

pdfplumber line candidates are independent heuristics, not ground truth. Mutual
unique spatial matches are required, with provisional IoU 0.5 and competing
overlap 0.2. Count or vertical-order agreement never authorizes a match. There is
no automatic candidate replacement or prose deletion. Every source candidate,
including possible text boxes, must be accounted for or flagged.

All engine images and independent embedded-image-region PNG crops are retained.
Region crops preserve rendered appearance, not original image-stream bytes.
Captions are associated only through explicit source groups; an empty list means
unknown association, not proof that no caption exists. Vector/chart/formula
coverage remains unproven and is reported.

## Exports and exclusions

Both formats render the same selected normalized model. Markdown includes source,
hash/version, status/settings, page markers, asset links and exclusion metadata.
Safe embedded HTML preserves uncertain tables and list-bearing pages. Its block
records delimit only each block's own content, avoiding duplicate parent text.
The saved file is reopened and checked for text, cells/spans, nesting/headings,
page identities and image associations. JSON is reparsed against the installed
schema and compared to the selected model.

Full-model/source validation runs **before** filters. Exclusions are export-only:

- A footnote needs the engine label, a numeric superscript and a lower-page region.
- A bibliography entry needs an explicit References/Bibliography section on that
  page and a DOI cue. A year or inline citation alone is insufficient.
- Ambiguous labels, cross-page/unlabelled references and uncertain entries stay.
  Requested ambiguous exclusions generate warnings.
- Removed IDs/classifications/reasons are recorded. Citation text stays; links to
  removed anchors are detached and logged. Raw/full evidence is unchanged.

These deliberately narrow rules do not promise complete reference removal.

## Validation meaning

`preservation-experimental-1` records its policy and SHA-256 identity. Every missing
NFKC comparison token (including punctuation, signs, units and multiplicity) is
reported; exported Unicode is not rewritten to match source extraction. Some
flags are tokenization, decorative leaders or encoding differences rather than
material loss. No coverage percentage is used as an acceptance threshold.

The profile is **uncalibrated**. It always emits a blocking finding, so the current
pipeline produces no `validated` documents or `outputs/` directory. Readable
drafts are `needs_review` under `review/`, with UNVERIFIED filename/status/notice.
Schema/export checks passing means the serialization is intact, not that the PDF
was accurately transcribed. Human evaluation and calibration remain release gates.
