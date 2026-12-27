"""Lightweight HTTP server for the Z-7 Research Trading Terminal (Phase 2).

Uses Python's standard library only — serves static web/ assets and read-only
JSON endpoints backed strictly by the Phase 1 Python trading engine.

Usage:
    python server.py
    python server.py --port 8000
"""

import argparse
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from trading_engine.report_data import TerminalDataStore


WEB_DIR = Path(__file__).parent / "web"
STORE: TerminalDataStore | None = None


class Z7RequestHandler(SimpleHTTPRequestHandler):
    """Serves Z-7 Research static files and authoritative JSON API endpoints."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        assert STORE is not None
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json({"status": "ok", "engine": "Z-7 Research (5-Factor Engine)", "mode": "historical_simulation"})
            return

        if path == "/api/config":
            self._send_json(STORE.get_config_payload())
            return

        if path == "/api/bundle":
            split = (params.get("split", ["dev"])[0] or "dev").lower()
            if split not in STORE.bundles:
                self._send_json({"error": f"Invalid split '{split}'. Expected 'dev' or 'test'."}, status=400)
                return
            self._send_json(STORE.bundles[split])
            return

        if path == "/api/symbol":
            symbol = params.get("symbol", [""])[0]
            if symbol not in STORE.symbol_series:
                self._send_json({"error": f"Unsupported symbol '{symbol}'."}, status=404)
                return
            self._send_json({"symbol": symbol, "bars": STORE.symbol_series[symbol]})
            return

        if path == "/":
            self.path = "/index.html"

        super().do_GET()

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output crisp and readable
        if "/api/" in (args[0] if args else ""):
            super().log_message(format, *args)


def main() -> None:
    global STORE
    parser = argparse.ArgumentParser(description="Z-7 Research Trading Terminal Server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    args = parser.parse_args()

    print("Loading Z-7 Research engine, cached NSE datasets, and authoritative split bundles...")
    try:
        STORE = TerminalDataStore(data_dir="data", reports_dir="reports")
    except FileNotFoundError as exc:
        print(f"\n[DATA SETUP REQUIRED]\n{exc}\n")
        raise SystemExit(1)
    print(
        f"Ready: {len(STORE.symbol_series)} symbols | "
        f"Dev dates: {len(STORE.bundles['dev']['dates'])} | "
        f"Test dates: {len(STORE.bundles['test']['dates'])}"
    )

    server = ThreadingHTTPServer((args.host, args.port), Z7RequestHandler)
    url = f"http://{args.host}:{args.port}"
    print(f"Z-7 Research running at {url}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Z-7 Research server.")
        server.server_close()


if __name__ == "__main__":
    main()
