"""Generate a tiny deterministic digital PDF for independent validator tests.

No model or PDF-authoring dependency. Five pages: normal, cropped, 90/180/270
degrees; known dose text, a headerless 2x2 ruled table, footnote and 2x2 image.
This is invented test content, never a repair of a user's document.
"""

import argparse
from pathlib import Path

from pdf_converter.storage import atomic_bytes


def fixture_bytes():
    content = (b"BT /F1 12 Tf 20 178 Td (Check dose: -10 mg.) Tj ET\n"
               b"20 160 m 280 160 l S 20 120 m 280 120 l S 20 80 m 280 80 l S\n"
               b"20 80 m 20 160 l S 150 80 m 150 160 l S 280 80 m 280 160 l S\n"
               b"BT /F1 12 Tf 30 140 Td (A) Tj ET BT /F1 12 Tf 160 140 Td (10 mg) Tj ET\n"
               b"BT /F1 12 Tf 30 100 Td (B) Tj ET BT /F1 12 Tf 160 100 Td (20 mg) Tj ET\n"
               b"BT /F1 8 Tf 20 30 Td (1 Source note.) Tj ET\n"
               b"q 6 0 0 6 270 30 cm /Im0 Do Q\n")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [6 0 R 7 0 R 8 0 R 9 0 R 10 0 R] /Count 5 >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"endstream",
               b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Length 12 >>\nstream\n" + bytes([0, 0, 255, 255, 0, 0, 0, 255, 0, 255, 255, 0]) + b"\nendstream"]
    for extra in (b"", b"/CropBox [10 20 290 190]", b"/Rotate 90", b"/Rotate 180", b"/Rotate 270"):
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] " + extra +
                       b" /Resources << /Font << /F1 3 0 R >> /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>")
    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(str(index).encode() + b" 0 obj\n" + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(b"xref\n0 " + str(len(offsets)).encode() + b"\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        data.extend(f"{offset:010} 00000 n \n".encode())
    data.extend(b"trailer\n<< /Size " + str(len(offsets)).encode() + b" /Root 1 0 R >>\nstartxref\n" + str(xref).encode() + b"\n%%EOF\n")
    return bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Use a fresh synthetic fixture path")
    atomic_bytes(args.output, fixture_bytes())
    print(args.output)
