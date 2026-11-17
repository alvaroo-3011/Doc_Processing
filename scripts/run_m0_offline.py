"""Opt-in real-PDF probe with all socket connections blocked for evidence."""

import argparse
from pathlib import Path
import socket

from pdf_converter.feasibility import run_probe
from pdf_converter.storage import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    args = parser.parse_args()
    attempts = []
    original_connect = socket.socket.connect

    def deny_connection(sock, address):
        attempts.append(str(address))
        raise RuntimeError("Network disabled for offline feasibility check")

    socket.socket.connect = deny_connection
    try:
        run_probe(args.pdf, args.output, args.model_dir)
    finally:
        socket.socket.connect = original_connect
        if args.output.is_dir():
            atomic_json(args.output / "network-check.json", {
                "method": "socket.socket.connect blocked during run_probe",
                "connection_attempts": attempts,
                "limitation": "Python socket instrumentation; not an OS packet capture",
            })
        print("NETWORK_CONNECT_ATTEMPTS", attempts)


if __name__ == "__main__":
    main()
