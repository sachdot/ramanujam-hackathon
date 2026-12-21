"""Serve the TRAFFIQ web prototype on http://localhost:3000.

Usage:
    python serve.py
"""

from __future__ import annotations

import argparse
import http.server
import os


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the TRAFFIQ prototype (app/ folder).")
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args()

    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app")
    handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(*a, directory=root, **kw)  # noqa: E731
    with http.server.ThreadingHTTPServer((args.host, args.port), handler) as server:
        print(f"TRAFFIQ prototype: http://localhost:{args.port}/  (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
