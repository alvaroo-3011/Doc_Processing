"""Opt-in M1/M2 live extraction with Python socket connects blocked."""

import argparse
from pathlib import Path
import socket

from pdf_converter.config import ExportOptions
from pdf_converter.single import convert_document
from pdf_converter.storage import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--format", choices=("json", "markdown"), required=True)
    args = parser.parse_args()
    attempts = []
    connect = socket.socket.connect

    def reject(sock, address):
        attempts.append(str(address))
        raise RuntimeError("Offline integration: network connection blocked")

    socket.socket.connect = reject
    try:
        result = convert_document(args.pdf, args.output, ExportOptions(args.format), model_dir=args.model_dir)
        print(result["status"], result["elapsed_seconds"], "seconds", flush=True)
    finally:
        socket.socket.connect = connect
        if args.output.is_dir():
            atomic_json(args.output / "network-check.json", {"method": "Python socket.socket.connect blocked during convert_document",
                "connection_attempts": attempts, "limitation": "Not an OS packet capture; setup downloads were separate"})
        print("NETWORK_CONNECT_ATTEMPTS", attempts, flush=True)


if __name__ == "__main__":
    main()
