# PDF Converter — Technical Architecture

Version: 0.1 · 15 October 2026 · Proposed implementation architecture.

Product requirements: [PRD.md](PRD.md). Interaction/output contract: [DESIGN.md](DESIGN.md). Agent instructions: [AGENTS.md](AGENTS.md).

## 1. Architecture decision

Build one installable Python package. The CLI and notebook call the same batch service. Use Marker through a narrow adapter; normalize extraction into a project-owned document model; validate and recover before rendering Markdown or JSON. Keep raw evidence so a conversion can be investigated without rerunning all model work.

Use local libraries, files, and a JSON manifest. No database, backend service, queue broker, agent framework, or runtime LLM orchestration is needed.

```mermaid
flowchart TD
    A[CLI or notebook] --> B[Preflight and manifest]
    B --> C[Marker extraction]
    C --> D[Normalize and compare tables]
    D --> E[Validate content and export]
    E --> F{Checks pass?}
    F -->|Yes| G[Validated outputs]
    F -->|Recoverable and attempts remain| H[Recovery queue]
    H --> D
    H -->|Re-extraction needed| C
    F -->|Unresolved| I[Review package]
    G --> J[Reports and ZIP]
    I --> J
```

The scheduler completes the first pass over eligible documents before servicing the recovery queue. Recovery may reuse intact raw extraction; it does not necessarily repeat Marker.

## 2. Package boundaries

Proposed paths, to create during implementation:

| Module/path | Responsibility |
| --- | --- |
| `src/pdf_converter/config.py` | Validated settings, profile identity, defaults |
| `src/pdf_converter/models.py` | Document, block, cell, issue, attempt, and result types |
| `src/pdf_converter/discovery.py` | Input enumeration, hashing, PDF preflight |
| `src/pdf_converter/marker_adapter.py` | Marker setup, conversion, raw JSON and asset capture |
| `src/pdf_converter/tables.py` | pdfplumber candidates, geometry matching, table recovery |
| `src/pdf_converter/normalize.py` | Mapping source blocks into the independent model |
| `src/pdf_converter/validation.py` | Structural, source-content, table, image, and export checks |
| `src/pdf_converter/exporters.py` | Markdown and JSON rendering from the same model |
| `src/pdf_converter/pipeline.py` | Per-document stages and bounded batch passes |
| `src/pdf_converter/storage.py` | Manifest, atomic writes, artifact routing, safe resume |
| `src/pdf_converter/reporting.py` | Reports, targeted diagnostics, ZIP assembly |
| `src/pdf_converter/__main__.py` | Minimal prompts and CLI options |
| `notebooks/convert_pdfs.ipynb` | Setup/upload/configuration/run/download wrapper |
| `schemas/document-v1.schema.json` | Public output schema |
| `tests/` | Fast synthetic tests plus opt-in real-PDF integration/evaluation |

Keep modules small, but do not create abstractions without a concrete use. The initial callable contract is `convert_folder(input_dir, config) -> BatchResult`; it must work without a terminal or notebook-specific globals. Heavy model initialization happens only when conversion is requested, not when importing public types or running unit tests.

## 3. Runtime and dependency gate

Candidate stack: Python, `marker-pdf`, `pdfplumber`, Pillow, an HTML parser where needed, and pytest. Choose a schema validator/model library only if it reduces duplicated validation. Pandas is not required merely to generate table HTML. Pin a tested dependency combination and record model identities; do not install unbounded latest versions in the notebook.

The existing notebook names `marker-pdf==2.0.0`, `pdfplumber==0.11.9`, and `Pillow==10.4.0`; these are observed historical settings, not compatibility recommendations.

Current upstream Marker documentation describes Markdown/JSON output, image extraction, and configurable processing. It also documents backend requirements that vary with mode/device. Treat the adapter and version choice as a feasibility gate: test on the intended local environment and a normal free Colab runtime. Do not assume a GPU, Docker, or a persistent inference service is available. Select a compatible pinned Marker release and text-layer configuration; if requirements cannot be met within scope, report evidence before proposing an alternative. [S1]

Disable external LLM integration explicitly. A dependency's default service configuration must not activate Gemini or another provider accidentally. Initial package/model downloads may use the network; after setup, processing must not send document content to an external service. A text-layer-only mode must report content it cannot extract rather than silently skipping it. Native local model processing is allowed; a scanned-document OCR product is not part of v1.

Record Python/OS/device, package versions, model revision or checksum when available, app revision, effective settings, and validation-profile version. If a model revision is not exposed, record that limitation rather than inventing one.

## 4. Independent document contract

JSON schema version starts at `1.0`. Finalize and test the exact schema in M1 before downstream use. Required conceptual fields are:

| Object | Fields and invariants |
| --- | --- |
| Root | `schema_version`, `document_id`, `source`, `processing`, `export`, `quality`, `pages`, `assets` |
| `source` | Original filename, full SHA-256, PDF page count; no machine-specific absolute path required in portable exports |
| `processing` | App/engine versions, model identity where known, effective profile, selected attempt, environment reference |
| `export` | Format, footnote/reference flags, excluded block IDs with classification/reasons |
| `quality` | Status, validation-profile version, findings and automatic-verification limitation |
| Page | `page_number` starting at 1, optional printed `page_label`, dimensions/rotation, ordered blocks |
| Block | Unique `id`, `type`, `order`, optional `parent_id`, source spans, text/HTML or type-specific payload |
| Source span | PDF page number and optional bounding box in normalized page coordinates |
| Table | Grid dimensions, cells, safe HTML where available, header assessment, candidate/provenance IDs, optional continuation link |
| Cell | Zero-based row/column, positive rowspan/colspan when known, text, optional source region |
| Asset | Unique ID, relative path, media type, checksum, source page/region, associated caption block IDs |
| Finding | Stable code, severity, stage, page/block/table references, evidence, and human-readable message |

Normalize coordinates into points with a top-left origin on the displayed, rotation-corrected page. Retain original coordinate metadata in diagnostics. Test crop boxes, rotations, and coordinate scaling before matching extractor regions.

Represent heading levels, list nesting, paragraph order, captions, footnotes, references, figures, and tables explicitly. Keep unknown block types as preserved content with a finding; never drop them silently. A flat ordered block list may use `parent_id` for hierarchy; do not output parent aggregate text and all child text as duplicate content.

Use the PDF byte hash as the document identity. Derive block IDs deterministically within a fixed source/configuration/model output; do not promise identical block IDs across changed model versions or extraction settings. Disk keys additionally disambiguate different filenames, case collisions, and duplicate inputs. Keep the full source hash even if directory names use a shortened suffix.

For headers, use an explicit assessment such as `known`, `none`, or `unknown`, with row indexes and evidence. The first row is not automatically a header. Unknown merged-cell spans or uncertain row alignment create a review finding; do not flatten away uncertainty to satisfy a schema. Preserve page-level table fragments instead of guessing cross-page joins.

## 5. Table extraction and validation

Use Marker's structures and a separate pdfplumber pass as candidate evidence. pdfplumber exposes table geometry, cells, configurable line/text strategies, and diagnostic views. It is a second heuristic extractor, not a ground-truth oracle. [S2]

Processing sequence:

1. Collect Marker tables, pdfplumber candidates, and original PDF text/geometry for candidate regions.
2. Normalize coordinates and establish unambiguous one-to-one regional matches using overlap, position, text, and structural evidence. Equal counts and matching vertical order do not establish correspondence.
3. Compare cell text, reading order, column association, headers, and known spans. Protect numbers, units, punctuation, signs, and references; ordinary token overlap can miss important changes.
4. Retain the better-supported candidate only when evidence satisfies the calibrated profile. Store both candidates and the reason. Do not replace every Marker table with pdfplumber output by default.
5. Account for unmatched regions from either extractor. A suspected text box or flowchart is not automatically a false positive because its words appear elsewhere on the page.
6. Allow a narrowly evidenced insertion/replacement without deleting unrelated prose or captions. A region-overlap threshold alone cannot authorize bulk deletion of text.
7. Keep unresolved candidates and issue a blocking finding. The original page/region image belongs in diagnostics where it helps review.

Headerless tables and one-row continuation fragments are valid shapes. Multi-page fragments retain their original page identities. A continuation link may be recorded when supported, but automatic merging is deferred.

Independent validation layers:

| Layer | Examples of checks |
| --- | --- |
| Input and page accounting | File opens; expected page count; every page represented; text-empty pages distinguished from legitimately blank/image pages |
| Structural | Schema valid; unique IDs; legal references; non-overlapping cell occupancy; no broken assets |
| Content | Per-page and per-region text accounting; suspicious loss/duplication; critical numeric strings and symbols |
| Table evidence | Candidate disagreements, region correspondence, row/column relationships, unknown headers/spans |
| Export fidelity | Reparse actual export, compare selected content and table structure against normalized data; verify relative asset links |
| Human/visual evaluation | Compare representative outputs with source PDFs, including cases where both extractors agree incorrectly |

Run source-retention checks on the full normalized model before optional exclusions. After exclusions, validate against the intended retained blocks and log removed IDs. Treat rendered page inspection as evaluation evidence, not an automatic universal guarantee.

Do not adopt the notebook's `0.98` coverage threshold as a release criterion. Select and version thresholds from labelled examples; maintain held-out evaluation. No aggregate score can override a known missing page or corrupted table cell. Before calibration, quality-sensitive outputs remain experimental and must not be claimed release-ready.

## 6. Attempts and recovery

An attempt is one scheduled document extraction/recovery plus validation cycle. Internal library retries must not create unrecorded document-level attempts.

| Attempt | Proposed strategy |
| --- | --- |
| 1 | Baseline Marker extraction, table candidates, normalization, validation, and requested export check |
| 2 | Target the failure: crop suspect table regions, select appropriate line/text extraction settings, repair normalization or assets from intact raw data |
| 3 | Use another evidence-based local strategy, or re-extract with a tested alternative profile when needed; validate again |

The exact recovery profile is chosen by failure category and documented in configuration. Profiles cannot relax acceptance rules. If no justified recovery remains, stop early and explain why; three is a ceiling, not a reason to repeat futile work.

States: `queued`, `processing`, `retry_pending`, `validated`, `needs_review`, `failed`, `unsupported`, `interrupted`. Completed batch counts use the four terminal outcomes: validated, needs_review, failed, unsupported. Interrupted runs are explicitly incomplete.

Record attempt start durably before work, then its outcome and evidence. Preserve each candidate in its own attempt directory. Select a final draft using evidence: prefer complete readable content over a later empty/crashed attempt; never label this draft validated while blocking issues remain.

Classify errors. Input corruption and unsupported scanning are terminal; table uncertainty may be recoverable; transient I/O may justify the same strategy again; environment failures stop the run. Do not catch interrupts as ordinary document errors. Avoid continuing after an unrecoverable model/resource failure without re-establishing a healthy worker.

## 7. Storage and restart behaviour

Follow the folder contract in DESIGN.md. Use temporary files followed by atomic replacement for manifests and individual artifacts. Stage complete document packages before promoting them into `outputs/`. Record success only after export validation and promotion complete. Never leave a partially written file in the successful-output location.

The manifest contains run ID, input names/hashes, configuration fingerprint, environment, all attempt records, current status, artifact paths/checksums, and timestamps. Flush after every attempt. Reports derive from this ledger rather than a separate success counter.

Explicit resume is supported only for an intact run workspace and unchanged source/configuration/profile identities. Verify recorded successful artifacts before skipping them. A started but incomplete attempt counts as consumed; continuing after interruption must not exceed the total of three. Changed inputs/configuration create a fresh run; exhausted items are not silently reset. Recompute reports from the ledger.

Reject overlapping input/output paths that could ingest generated artifacts. Normalize filenames, handle Windows-reserved names and case collisions, and never trust PDF metadata or filenames as path instructions. Escape output HTML, disable active content, and keep all file writes within the declared run workspace.

Process one document at a time initially, close page resources, avoid retaining all batch images in memory, and initialize models once where the library allows. Measure real memory use; `gc.collect()` is not proof that GPU or model memory was released.

## 8. Existing notebook audit and reuse plan

Inspected: `Functions_Marker_Transformations.ipynb`, 36 cells.

Source SHA-256: `b551e82e50b5480c025bef8b4a48d2469aa64673c210760f0e55014a1a128ecc`.

This was a static source review only. No notebook cells, dependency installation, or model conversions were executed. Cell indexes below are zero-based.

| Observed implementation | Reuse decision |
| --- | --- |
| Cell 4: `extract_marker_json` with file checks and raw output | Reuse the separation of conversion and saving; replace name-based renderer check with a tested adapter contract and capture assets. |
| Cell 6: `extract_pdfplumber_tables`, page/bbox metadata and single-row handling | Reuse the candidate-collection idea. Rewrite header inference: multi-row tables currently assume the first row is a header. Preserve raw line breaks, unknown cells, and geometry instead of normalizing irreversibly. |
| Cells 7, 18, 20, 32: four definitions of `replace_marker_tables` | Replace with one tested strategy module. Definitions and invocation order currently change behaviour. |
| Cells 7, 20, 32: count checks and pairing tables by vertical order | Replace with regional/content matching and ambiguity detection. |
| Cells 20/32: page-level token coverage used to ignore some candidates | Do not carry over as an automatic acceptance rule; words present elsewhere do not prove table structure was preserved. |
| Cell 11: sorted PDF iteration, exception isolation, stage recording | Reuse the orchestration idea. Add retries, incremental persistence, typed outcomes, and final validation before success. |
| Cell 15: IDs, table content, page references, audit comparison | Reuse selected structural checks. It validates copied resolved-table data, not source accuracy. Its expected resolved file and metadata differ from later replacement functions. |
| Cell 3: image extraction disabled | Change for the confirmed image-preservation requirement. |
| Cell 1 and path cells: Drive mount and hard-coded `/content/...` paths | Remove from the shared core and replace with the approved upload/download entry flow. |

Do not import the notebook wholesale. Preserve it as a reference outside executable application imports. Before reusing a function, isolate it, document its input/output contract, and demonstrate its behaviour on source-backed fixtures. Its presence is not evidence of correctness or of a tested dependency combination.

## 9. Test and build sequence

Follow PRD milestones M0–M5. Build fast unit tests without loading Marker models. Use generated fixtures for corruption and edge cases; reserve real guidance files for integration and evaluation. Keep large PDFs, model weights, derived reports, and user documents out of Git unless explicitly intended and permitted.

Critical regression cases: equal table counts with swapped regions; a missing table that appears as ordinary text; a headerless multi-row table; one-row continuation; numbers or units lost while token overlap stays high; merged cells; duplicated parent/child text; image-only figure pages in otherwise digital PDFs; ambiguous reference exclusion; corrupted exports; interrupted promotion; resume after an exhausted retry budget; and filename collisions.

Record what actually ran, including clean-kernel notebook execution and genuine local/Colab smoke runs. An environment unavailable to the coding agent remains untested; produce a small verification procedure rather than claiming it passed. The representative PDF set is not included in this foundation package.

## 10. Sources and remaining decisions

Sources checked on 15 October 2026:

- [S1 — Marker official repository and README](https://github.com/datalab-to/marker). Use the chosen release's documentation during implementation; the default branch can change.
- [S2 — pdfplumber official repository](https://github.com/jsvine/pdfplumber). Table APIs and geometry/strategy capabilities.
- [S3 — Google Colab FAQ](https://research.google.com/colaboratory/faq.html). Runtime lifecycle and resource limits.
- [S4 — OpenAI AGENTS.md guidance](https://developers.openai.com/codex/guides/agents-md). Project instruction-file discovery.

Open technical decisions: tested package/model pins; actual local Python/OS target; supported figure extraction fallback; thresholds; representative table categories; and measured resource envelope. These are implementation investigations, not permission checkpoints. Preserve the confirmed requirements; document evidence before revising a technical choice.
