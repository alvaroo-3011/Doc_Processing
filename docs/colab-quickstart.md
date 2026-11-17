# Single-PDF converter in Google Colab — 0.1.1

This bundle exposes the existing M1/M2 core in a new Colab notebook. Do not use the
old `m0_feasibility_colab.ipynb` for this workflow.

1. Unzip `pdf-converter-colab-0.1.1.zip` on your computer.
2. In Colab, choose **File → Upload notebook**, then select
   `convert_single_pdf_colab.ipynb`. Use a fresh Python 3.12/3.13 **CPU** runtime.
3. Run step 1. When its file picker appears, select exactly these two files:
   `guidance_pdf_converter-0.1.1-py3-none-any.whl` and `requirements-cpu.lock`.
   **Do not upload the ZIP or PDF in this step.**
4. Run step 2 to download the pinned models/font. No Drive mount, API key or GPU.
5. Run step 3 and upload **one digital PDF**. The Borderline Classification Manual
   works as a comparison with the earlier M0 run. Scanned-only inputs are unsupported.
6. In step 4 choose `markdown` or `json`. Leave footnotes and references included
   unless you deliberately want conservative export-only exclusions.
7. Run step 5. It uses the shared converter in a private worker, leaving the Colab
   kernel's packages alone. First imports can be slow. `needs_review` is expected.
8. Run step 6 to download the result ZIP. Unzip locally and open **report.md** first,
   then `review/<document-key>/document.UNVERIFIED.md` or `.json`.

The result contains separate image files, original page references, a source copy,
automatic-check findings and raw diagnostics. Models, environments, caches and
`_work/` are excluded. Diagnostics can contain private source content; the archive
is for your use, not automatic publication.

## If something fails

Run the final download cell even after setup or conversion fails. Setup diagnostics
can be downloaded before any PDF upload. A repeated conversion cell shows its
saved result/error without silently trying again. Changed PDF/settings or missing
artifacts are refused; nothing is overwritten. A processing/interrupted state is
not a completed conversion. This is not batch recovery or resume.

For a different PDF/format or a justified fresh attempt, first download existing
results, then restart from setup. Setup creates a new private session and clears
old notebook selections; old files are not deleted. Download before Colab expires:
an expired runtime cannot be recovered automatically.

Do not change dependency pins to work around a runtime failure. Keep the ZIP with
the diagnostic report. Other Python minor versions are not supported.

## Evidence and limits

The M1/M2 core is experimentally checked locally. The old 0.0.3 feasibility
notebook has actual Colab evidence. This **new** notebook still requires an actual
Colab run before it can be described as Colab-tested. Local tests exercise its
real cells and worker boundary; they do not simulate Google's infrastructure.

All current usable exports remain **UNVERIFIED / needs_review**. Checks detect
possible missing text and damaged tables; they do not automatically repair them
or guarantee accuracy. Review flagged source pages before downstream/RAG use.
Batch conversion, recovery/resume and full accuracy evaluation are still pending.
