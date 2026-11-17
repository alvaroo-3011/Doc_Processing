# PDF Converter — Product Requirements

Version: 0.1 · 15 October 2026 · Foundation specification; implementation has not started.

## 1. Purpose

Turn a folder of digital PDFs into traceable Markdown or structured JSON for RAG ingestion and analysis with AI assistants. Reduce repeated notebook work, manual table repair, and uncertainty about whether conversion succeeded.

The product is a small Python tool with a command-line entry point and a thin Jupyter/Google Colab notebook. It has no web interface. AI coding agents build the software; running the converter does not require a coding agent or a language-model API.

The primary reference documents are European Commission guidance PDFs comparable to those used in the user's RAG. This project is separate from that RAG and does not promise compatibility with its existing loader.

## 2. Confirmed requirements

These decisions come from the project interview and take precedence over implementation convenience.

| ID | Requirement |
| --- | --- |
| R01 | Accept a folder of PDFs. Version one supports digital PDFs with selectable text. |
| R02 | Ask for the input location and one output format: Markdown or JSON. Create output folders automatically. |
| R03 | Use Marker as the primary conversion engine. Inspect existing code and reuse sound parts. |
| R04 | Provide an independent, documented JSON structure. Do not tie public output to Marker internals or the existing RAG loader. |
| R05 | Preserve main text, headings, lists, document structure, tables, and source page references. |
| R06 | Save images and figures as separate files with links and source-page information. |
| R07 | Make footnotes and bibliographic references independently configurable; preserve both by default. |
| R08 | Validate outputs, including table extraction. A completed process alone is not a successful conversion. |
| R09 | Complete a first pass over all eligible files, then retry only failures. Use at most three attempts per document in a run. |
| R10 | Separate failed documents for recovery. After unresolved attempts, retain a clearly marked draft separately and flag it for review. |
| R11 | Support local Python and Jupyter/Google Colab using the same core implementation. In Colab, upload PDFs per session and download results; no Drive mounting requirement. |
| R12 | Target batches of 10–50 PDFs. Measure actual page counts, runtimes, and memory before claiming capacity or speed. |
| R13 | Exclude paid processing from version one. Reconsider only as a later scope change. |
| R14 | Codex handles routine implementation autonomously. Bring scope changes and destructive actions to the user. |

## 3. Engineering defaults

These are practical starting decisions, not additional interview answers. Agents may improve them within the confirmed scope and record the reason.

- Preserve original PDFs byte-for-byte. Separation means copying failed PDFs into the run workspace, never moving the user's originals.
- Process only the selected folder's direct files. Reject mixed non-PDF files before conversion and list them; report subfolders as outside the selected scope. No silent recursive scan.
- Process documents sequentially and reuse model resources where safe. Avoid parallel model copies in limited-memory environments.
- Keep all content in raw diagnostics. Apply footnote/reference exclusion only when building the requested export, and log exclusions.
- Disable external LLM services entirely in version one, including free-tier services. This is the simplest implementation of the no-paid-processing boundary; local extraction models remain allowed.
- Use a fresh run directory by default. An explicit resume of an existing intact run must validate its input/configuration identity first.
- Preserve Unicode. Start evaluation with the actual supplied guidance languages; make no untested multilingual accuracy claim.
- Provide machine-readable JSON diagnostics and a concise Markdown report. Successful exports and review drafts must never share the same output directory.

## 4. User journey

1. Install the pinned environment locally, or run the notebook setup cell in Colab.
2. Supply the PDF folder; in Colab, upload PDFs into the notebook's input folder.
3. Select Markdown or JSON. Advanced settings are optional; defaults preserve footnotes and references.
4. See a brief input count, output location, and processing progress.
5. Allow the first pass and targeted recovery passes to run without further prompts.
6. Receive successful files, images, a batch summary, and separate review packages for unresolved documents.
7. In Colab, download one ZIP containing the run's deliverable folders and reports.

The tool must not ask the user to choose a destination filename for each PDF or manually select a recovery strategy during the batch.

## 5. Quality and failure semantics

`validated` means the configured automatic checks passed. It must never be described as guaranteed transcription accuracy or manual verification.

| Outcome | Meaning | User-visible location |
| --- | --- | --- |
| `validated` | Export is structurally valid and no blocking extraction checks remain | `outputs/<document>/` |
| `needs_review` | A readable draft exists but extraction or fidelity remains uncertain | `review/<document>/` |
| `failed` | No usable draft could be produced | `review/<document>/` with source and diagnostics |
| `unsupported` | PDF is outside the supported input class, such as a scanned-only document | `review/<document>/` with explanation |
| `interrupted` | Processing was interrupted; no completed outcome can be claimed | Manifest and partial diagnostics |

Required checks include valid output structure, original page accounting, unique block identities, image-link integrity, suspicious text loss, and table content/structure/region checks. Assess the final exported file as well as the intermediate representation. Count agreement between two extractors is insufficient evidence of correct tables.

Retries must address the diagnosed problem. Re-run an identical strategy only for a documented transient failure. Stop early for non-recoverable conditions such as a corrupt file or unsupported input; log why fewer than three attempts occurred. A missing dependency or exhausted disk is a run-level problem, not grounds to spend every document's retry budget.

## 6. Scope boundaries

Version one does not include a website, GUI, hosted service, account system, Google Drive integration, paid APIs, scanned-document OCR workflow, translation, summarization, embeddings, chunking, vector storage, retrieval, or direct modification of the existing RAG project.

Complex tables may be preserved as page-level fragments with explicit uncertainty. Automatic merging across pages is not required. Missing content must never be reconstructed by guessing. Handwriting, password recovery, and guaranteed interpretation of charts/formulas are outside scope; preserve available material and report extraction limitations.

## 7. Acceptance criteria

| ID | Observable acceptance criterion |
| --- | --- |
| A01 | A clean installation can run the documented local flow and the notebook from a fresh kernel. Record actual environments tested. |
| A02 | Valid PDFs are enumerated deterministically; empty/missing folders and mixed files produce actionable messages before expensive work. Uppercase `.PDF` is accepted. |
| A03 | Source checksums before and after a run match. Output filenames cannot collide or escape the run directory. |
| A04 | JSON conforms to the project's versioned schema. Both formats preserve the same selected content, page provenance, and image associations on fixtures. |
| A05 | Turning off footnotes or references removes only confidently identified content from the export; raw extraction remains available and exclusions are recorded. Ambiguity preserves content and generates a warning. |
| A06 | A failed PDF does not prevent valid siblings from completing. Pass two and three exclude documents already validated. Total attempts never exceed three, including after resume. |
| A07 | Uncertain drafts never enter `outputs/`; their filename and internal metadata or opening notice identify them as unverified. |
| A08 | Tests detect lost pages, missing images, table cell loss, swapped columns, incorrect header assumptions, and count-equal but mismatched table regions. |
| A09 | Reports reconcile every input with exactly one current status, attempt history, source identifier, and artifact location. |
| A10 | An actual representative batch of 10–50 PDFs completes or produces explicit terminal outcomes, with page counts, elapsed time, memory observations, and environment recorded. Synthetic repetitions alone do not prove this. |
| A11 | The downloaded Colab ZIP opens locally, has no broken relative asset links, and separates validated outputs from review drafts. |
| A12 | Runtime conversion makes no external LLM/API calls and requires no API key. Initial dependency/model downloads are disclosed separately. |

### Evidence set and release gate

Proposed minimum: six representative guidance PDFs, with four for development/calibration and two held out until evaluation. Include text-heavy guidance, multiple tables on a page, figures, and a long document. Include borderless, merged-cell, or multi-page tables where they occur in the supplied corpus; report absent categories as untested.

For the evaluation set, compare every table against its source page, inspect figure coverage, and sample text/heading order on the first, middle, last, and flagged pages. Record reviewed cells, errors, missing or extra tables, and false alarms. Add small synthetic PDFs with deliberately planted failures to test validators independently of Marker.

Release requires no known material table corruption or missing content in files marked `validated` on this set. Known difficult documents may end in `needs_review`, but this is a limitation, not an extraction success. Publish the validated/review/failed counts and fix false passes before release. Do not invent an accuracy percentage or relax validation merely to improve the success count.

Numeric thresholds for text coverage and region matching remain provisional until calibrated and checked against the held-out examples. If evidence is missing, label the implementation experimental; do not claim release acceptance.

## 8. Delivery milestones

| Milestone | Deliverable and completion evidence |
| --- | --- |
| M0 — Feasibility | Review existing code, obtain representative PDFs, select and pin a tested Marker/dependency combination, prove one real PDF works locally and in Colab. |
| M1 — Single document | Versioned normalized model, JSON/Markdown exports, images, provenance, and meaningful fixture tests. |
| M2 — Validation | Region-based table checks, independent source checks, exclusion handling, and explicit uncertain outcomes. |
| M3 — Batch/recovery | Three-pass scheduling, isolated failures, atomic artifacts, manifests, and safe resume of an intact run. |
| M4 — Usability | Minimal CLI, thin upload/download notebook, portable ZIP, and concise documentation. |
| M5 — Evaluation | Representative batch, held-out review, regression results, measured limitations, and reproducible release instructions. |

Milestones organize work across sessions; they are not mandatory user-approval pauses. A future `PROGRESS.md` should record completed evidence and the next runnable step.

## 9. Current evidence and open items

The existing notebook was inspected statically, not executed. It provides useful prototypes, but is not a validated starting application. Details are in [architecture.md](architecture.md).

Still needed: representative source PDFs; page-count/size distribution; a clean dependency/runtime trial; and calibrated validation thresholds. Codex may resolve technical defaults autonomously from evidence. Ask the user only for unavailable inputs or choices that change the agreed scope.

Related documents: [DESIGN.md](DESIGN.md), [architecture.md](architecture.md), [AGENTS.md](AGENTS.md).
