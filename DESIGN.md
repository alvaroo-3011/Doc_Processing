# PDF Converter — Interaction and Output Design

Version: 0.1 · 15 October 2026 · Proposed interaction contract, not implemented commands.

## 1. Design principles

Make the common workflow short: provide PDFs, select a format, collect results. Explain uncertainty at the document and page level. Preserve originals. Keep technical tracebacks in diagnostics rather than routine progress messages.

This specification replaces a visual design system for a tool without a graphical interface. There is no branding, colour palette, browser UI, or dashboard to implement.

## 2. Local interaction

Proposed entry point: `python -m pdf_converter`.

Ask only for missing required values:

```text
Input folder: C:\Documents\PDFs
Output format: 1 Markdown / 2 JSON: 2

Found 24 PDFs. Footnotes: included. References: included.
Results: C:\Documents\PDFs_converted\20261015T145500Z-a12f
Starting pass 1 of up to 3.
```

The date/run suffix above is illustrative. Input paths containing spaces, Unicode, or surrounding pasted quotes must work. Validate the folder before loading models. An invalid format selection should ask again; no hidden default that changes the requested output.

The default result root is a sibling named `<input-folder>_converted`, with a new unique run directory. If it cannot be created, explain the problem and offer one alternative output-root prompt. Never replace an existing run implicitly.

Proposed non-interactive equivalent:

```bash
python -m pdf_converter --input "./PDFs" --format json
```

Advanced options: `--output-root`, `--exclude-footnotes`, `--exclude-references`, and `--resume <run-directory>`. These are a design contract for implementation, not evidence that a CLI exists today. A complete non-interactive invocation must never prompt unexpectedly.

## 3. Notebook interaction

Use one thin notebook with clearly labelled cells:

1. **Set up:** install a pinned package/environment, report versions, and check the runtime. Display any model download before starting it.
2. **Add PDFs:** upload multiple PDFs into a fresh session input folder. A local Jupyter user supplies a folder path instead. Colab-specific imports stay in this entry layer.
3. **Choose output:** a small configuration cell selects `markdown` or `json`; footnotes and references default to included.
4. **Convert:** call the shared Python batch function and display progress/results.
5. **Download:** create and offer one results ZIP. Also make completed document folders available for download before the whole batch finishes where practical.

The notebook must not mount Drive, duplicate extraction functions, depend on cells executed out of order, or require the user to modify core code. Distribution should include the notebook and an installable package artifact; a tested release URL may later simplify setup, but do not invent one.

Free Colab resources and session lifetime are not guaranteed. Persist progress after each attempt and make completed work downloadable. Files left only in an expired runtime are not recoverable by the app. Restoring a lost runtime automatically is outside version one. See the [official Colab FAQ](https://research.google.com/colaboratory/faq.html).

## 4. Folder and file contract

Each run uses these paths. `<doc-key>` is a filesystem-safe label with a collision-resistant identifier; `manifest.json` maps it to the original filename and full source checksum.

| Path relative to run directory | Contents |
| --- | --- |
| `manifest.json` | Input identities, configuration, environment, attempt ledger, status, and artifact paths |
| `report.md` | Human-readable summary and review actions |
| `report.json` | Machine-readable summary and findings |
| `outputs/<doc-key>/document.json` OR `document.md` | Selected export for a validated document |
| `outputs/<doc-key>/assets/` | Referenced image/figure files |
| `outputs/<doc-key>/validation.json` | Automatic-check results and their limits |
| `review/<doc-key>/source.pdf` | Copy of an unresolved or unsupported original, when readable/copyable |
| `review/<doc-key>/document.UNVERIFIED.json` OR `.md` | Best usable draft, if one exists |
| `review/<doc-key>/assets/` | Draft assets |
| `review/<doc-key>/issues.json` | Reasons, source pages, attempt outcomes, and suggested manual checks |
| `diagnostics/<doc-key>/attempt-01/` | Raw extraction, candidate tables, checks, and targeted page/region images |
| `_work/retry/<doc-key>/source.pdf` | Working copy queued for recovery; originals remain untouched |

Attempt directories continue with `attempt-02` and `attempt-03`. If no draft is usable, omit the draft rather than writing an empty file that looks successful. All final export links use relative paths.

The ZIP includes the run manifest, reports, `outputs/`, `review/`, and `diagnostics/`. Exclude `_work/`, dependency caches, model weights, and environment secrets. Do not include successful original PDFs unnecessarily. Diagnostics can include PDF excerpts, so the ZIP is a local user deliverable, not something to publish automatically.

## 5. Progress and final summary

Use concise messages with document index, attempt, stage, and outcome:

```text
[7/24] guidance.pdf — attempt 1/3 — checking tables
[7/24] guidance.pdf — retry queued: table mismatch on PDF page 12
Pass 1 finished: 21 validated, 3 queued for recovery.
```

Illustrative completion message:

```text
24 PDFs processed: 22 validated, 1 needs review, 1 failed.
Validated means the automatic checks passed; it is not a manual accuracy guarantee.
Review: guidance.pdf — PDF page 12 — uncertain column alignment.
Results: <absolute run path>
Report: <absolute report path>
```

Do not label `needs_review` as success. Use original PDF page numbers starting at 1; include a printed page label separately when reliably extracted. Never substitute a printed label for the PDF page index.

## 6. Export presentation

**Markdown:** identify source filename, checksum, schema/export version, selected filters, and validation status in a compact preamble. Add explicit PDF page markers. Preserve heading/list order. Link figures with relative asset paths and extracted captions, without invented descriptions. Render simple tables as Markdown only when structure is preserved; use safe embedded HTML for headerless or complex tables. Do not invent headers to satisfy Markdown syntax.

**JSON:** use the project schema defined in [architecture.md](architecture.md), with page/block structure, table cells, assets, provenance, export settings, and quality findings. This is independent of Marker's JSON.

**Unverified drafts:** JSON carries `quality.status: "needs_review"`. Markdown begins with a visible unverified notice and affected pages. Both use the `UNVERIFIED` filename and remain under `review/`. A `failed` document has no usable draft; retain its source and diagnostics only.

**Exclusions:** removing footnotes/references is an export operation. Record excluded block IDs and reasons. When classification is uncertain, retain the content with a warning. Do not remove ordinary text merely because it contains a citation or a number.

## 7. Error behaviour

| Condition | Behaviour |
| --- | --- |
| Empty/missing input folder | Explain and request a valid path in interactive mode; non-interactive error otherwise |
| Non-PDF file in selected folder | List offending files and stop preflight; do not silently convert a subset |
| Subfolder present | List as not scanned; process direct PDF files only |
| Corrupt or password-protected PDF | Isolate the document and explain; no password bypass or futile repeated attempts |
| Scanned-only or mixed pages requiring OCR | Mark unsupported or retain an incomplete draft for review; never claim full conversion |
| Ambiguous table | Queue evidence-based recovery; then retain an unverified draft if unresolved |
| Missing model/dependency or unwritable storage | Stop the affected run, preserve completed outputs, show remediation |
| User interruption | Flush available status safely; mark unfinished work interrupted |

Proposed exit codes: `0` all documents validated; `1` run/input/environment failure; `2` batch finished with review/failed/unsupported documents; `130` user interruption. Reports remain the detailed authority.

## 8. Remaining validation

Verify the upload/download flow in an actual Colab session and local notebook, the shell quoting on the tested local platform, and portable relative paths in extracted ZIPs. This document specifies intended behaviour; no runtime usability test has yet occurred.
