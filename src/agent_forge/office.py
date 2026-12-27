"""Serve the Agent Forge office dashboard with the Python standard library."""

import argparse
import json
from contextlib import suppress
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


class OfficeRequestHandler(BaseHTTPRequestHandler):
    """Serve the packaged office page and a small health endpoint."""

    def do_GET(self) -> None:
        """Respond to the office page or health check."""
        request_path = urlsplit(self.path).path

        if request_path == "/healthz":
            self._send_response(
                HTTPStatus.OK,
                json.dumps({"status": "ok"}).encode("utf-8"),
                "application/json; charset=utf-8",
            )
            return

        if request_path not in {"/", "/office"}:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        page = Path(__file__).with_name("office.html").read_bytes()
        self._send_response(HTTPStatus.OK, page, "text/html; charset=utf-8")

    def _send_response(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    """Start the local office dashboard."""
    parser = argparse.ArgumentParser(description="Run the Agent Forge office dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    with ThreadingHTTPServer((args.host, args.port), OfficeRequestHandler) as server:
        print(f"Agent Forge Office: http://{args.host}:{args.port}", flush=True)
        with suppress(KeyboardInterrupt):
            server.serve_forever()


if __name__ == "__main__":
    main()
