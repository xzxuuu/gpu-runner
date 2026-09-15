#!/usr/bin/env python3
"""Serve a result directory for a fixed interval, then exit cleanly."""

from __future__ import annotations

import argparse
import functools
import http.server
import time
from pathlib import Path


def serve(directory: Path, port: int, ttl_seconds: int) -> None:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
    server.timeout = min(1.0, float(ttl_seconds))
    deadline = time.monotonic() + ttl_seconds
    try:
        while time.monotonic() < deadline:
            server.handle_request()
    finally:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--ttl-seconds", type=int, required=True)
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.error("--directory must exist")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be in 1..65535")
    if not 1 <= args.ttl_seconds <= 1800:
        parser.error("--ttl-seconds must be in 1..1800")
    serve(args.directory, args.port, args.ttl_seconds)


if __name__ == "__main__":
    main()
