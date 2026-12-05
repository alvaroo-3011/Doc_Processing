# Convert a folder of PDFs in Google Colab (0.2.0)

This bundle converts one or many digital PDFs to Markdown or JSON with the same
converter as the local command `python -m pdf_converter`.

**Status:** locally checked with simulated Colab file upload/download; a real
Colab run has not yet been recorded. The validation profile is uncalibrated, so
every usable result is `needs_review` (UNVERIFIED) for now.

## Files in this bundle

| File | Use |
| --- | --- |
| `convert_pdfs_colab.ipynb` | The notebook to open in Colab |
| `guidance_pdf_converter-0.2.0-py3-none-any.whl` | Upload in step 1 |
| `requirements-cpu.lock` | Upload in step 1 (tested pins; do not edit) |
| `bundle-index.json` | Checksums of the files above |

## Steps

1. Unzip the bundle on your computer. In Colab choose **File → Upload notebook**
   and pick `convert_pdfs_colab.ipynb`. Use a fresh Python 3.12/3.13 CPU runtime.
2. **Step 1 (setup):** upload exactly the wheel and the lock file. Wait for
   "Private worker ready".
3. **Step 2 (models):** downloads and verifies the pinned layout model and font.
4. **Step 3 (upload):** select your PDFs. You can repeat this cell to add more,
   but only before converting. Non-PDF files are rejected.
5. **Step 4 (settings):** choose `markdown` or `json`; footnotes and references
   are kept unless you untick them.
6. **Step 5 (convert):** pass 1 processes every PDF, then recovery passes retry
   only documents with a recorded recoverable cause (max 3 attempts each). If it
   stops or you interrupt it, run the cell again to continue the same run.
7. **Step 6 (download):** saves one ZIP. Open `report.md` first.

## Inside the ZIP

- `report.md` / `report.json`: counts, every PDF's status, attempts and location.
- `review/<document>/`: UNVERIFIED drafts, images, `issues.json` and a source copy.
- `outputs/<document>/`: only documents that passed the automatic checks
  (none yet with the current profile).
- `diagnostics/`: raw extraction and check evidence; may contain PDF content.

Download before the Colab runtime ends; expired runtimes cannot be recovered.
Do not publish the ZIP automatically.
