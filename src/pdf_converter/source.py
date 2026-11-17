"""Read-only independent PDF evidence, separate from Marker and normalization."""

import io

from .storage import atomic_bytes, sha256


def collect_source(pdf):
    import pdfplumber

    pages = []
    with pdfplumber.open(pdf) as document:
        for number, original in enumerate(document.pages, 1):
            # pdfplumber has already applied PDF rotation to its top-left frame.
            page = original.crop(original.cropbox)
            left, top = page.bbox[:2]

            def bbox(value):
                return [value[0] - left, value[1] - top, value[2] - left, value[3] - top] if value else None

            tables = []
            for index, table in enumerate(page.find_tables(), 1):
                tables.append({"id": f"source-p{number}-table-{index}", "bbox": bbox(table.bbox),
                    "rows": table.extract(), "cells": [bbox(cell) for cell in table.cells],
                    "row_cells": [[bbox(cell) for cell in row.cells] for row in table.rows],
                    "header_assessment": "unknown"})
            pages.append({"page_number": number, "page_label": None, "width": page.width,
                "height": page.height, "rotation": original.rotation, "text": page.extract_text() or "",
                "words": [{"text": word["text"], "bbox": bbox([word[k] for k in ("x0", "top", "x1", "bottom")])}
                          for word in page.extract_words()],
                "image_regions": [{"bbox": bbox([image[k] for k in ("x0", "top", "x1", "bottom")])} for image in page.images],
                "tables": tables, "coordinate_metadata": {"mediabox": list(original.mediabox),
                    "cropbox": list(original.cropbox), "displayed_origin": [left, top],
                    "system": "top-left displayed crop, PDF points", "engine_frame_verified":
                    original.rotation == 0 and original.cropbox == original.mediabox and left == 0 and top == 0}})
            original.close()
    return {"evidence_version": "source-1", "page_count": len(pages), "pages": pages}


def capture_images(pdf, source, destination):
    """Capture visible embedded image regions; not an original-stream claim."""
    import pdfplumber

    assets, errors = [], []
    with pdfplumber.open(pdf) as document:
        for page_info, original in zip(source["pages"], document.pages, strict=True):
            left, top = original.cropbox[:2]
            for index, image in enumerate(page_info["image_regions"], 1):
                box = image["bbox"]
                absolute = (box[0] + left, box[1] + top, box[2] + left, box[3] + top)
                try:
                    crop = original.crop(absolute).to_image(resolution=144).original
                    data = io.BytesIO()
                    crop.save(data, format="PNG")
                    name = f'source-page-{page_info["page_number"]:03}-image-{index:02}.png'
                    atomic_bytes(destination / "assets" / name, data.getvalue())
                    assets.append({"path": "assets/" + name, "sha256": sha256(destination / "assets" / name),
                                   "page_number": page_info["page_number"], "bbox": box,
                                   "method": "source-page-region-render"})
                    crop.close()
                except (ValueError, OSError) as error:
                    errors.append({"page_number": page_info["page_number"], "bbox": box, "error": str(error)})
            original.close()
    return assets, errors
