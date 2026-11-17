"""Render source pages for read-only feasibility review; never edits the PDF."""

import argparse
from pathlib import Path

import pypdfium2 as pdfium


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pages", type=int, nargs="+", required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with pdfium.PdfDocument(args.pdf) as document:
        for number in args.pages:
            if not 1 <= number <= len(document):
                raise ValueError(f"Page outside PDF: {number}")
            page = document[number - 1]
            bitmap = page.render(scale=1.5)
            try:
                bitmap.to_pil().save(args.output / f"source-page-{number:03}.png")
            finally:
                bitmap.close()
                page.close()


if __name__ == "__main__":
    main()
