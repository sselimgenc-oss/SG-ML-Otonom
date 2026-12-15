#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8787

DASHBOARD_REL = Path("trader/var/dashboard.html")
OPS_AUDIT_REL = Path("trader/docs/devir/OPS_AUDIT_REPORT.json")
DIGEST_REL = Path("trader/var/telegram_dry_run_digest.json")
FORWARD_REL = Path("trader/docs/devir/FAZ_H_VIRTUAL_FORWARD_REPORT.json")
ML1_REL = Path("trader/docs/devir/FAZ_F_ML1_SHADOW_REPORT.json")


def _read_json_file(path: Path) -> Any | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _has_traversal(raw_path: str) -> bool:
    decoded = urllib.parse.unquote(raw_path)
    if ".." in raw_path or ".." in decoded:
        return True
    if "\\" in raw_path or "\\" in decoded or "\x00" in decoded:
        return True
    return False


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    *,
    base_dir: Path = Path("."),
) -> ThreadingHTTPServer:
    resolved_base = Path(base_dir).resolve()

    class ReadOnlyDashboardHandler(BaseHTTPRequestHandler):
        server_version = "SGMLReadOnly/1.0"

        def _send_bytes(
            self,
            status: int,
            body: bytes,
            content_type: str,
            *,
            extra_headers: dict[str, str] | None = None,
            head_only: bool = False,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Read-Only-Mode", "true")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if not head_only:
                self.wfile.write(body)

        def _send_json(
            self,
            status: int,
            payload: Any,
            *,
            extra_headers: dict[str, str] | None = None,
            head_only: bool = False,
        ) -> None:
            body = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
            self._send_bytes(
                status,
                body,
                "application/json; charset=utf-8",
                extra_headers=extra_headers,
                head_only=head_only,
            )

        def _reject_write(self) -> None:
            self._send_json(
                405,
                {"error": "read_only_server_live_execution_disabled"},
                extra_headers={"Allow": "GET, HEAD"},
            )

        def _handle_read(self, *, head_only: bool) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            raw_path = parsed.path

            if _has_traversal(self.path) or _has_traversal(raw_path):
                self._send_json(404, {"error": "not_found"}, head_only=head_only)
                return

            if raw_path == "/":
                dash_path = (resolved_base / DASHBOARD_REL).resolve()
                if not dash_path.is_file():
                    self._send_json(404, {"error": "dashboard_not_found"}, head_only=head_only)
                    return
                body = dash_path.read_bytes()
                self._send_bytes(200, body, "text/html; charset=utf-8", head_only=head_only)
                return

            if raw_path == "/api/health":
                audit = _read_json_file((resolved_base / OPS_AUDIT_REL).resolve())
                payload: dict[str, Any]
                if isinstance(audit, dict):
                    payload = dict(audit)
                else:
                    payload = {"status": "not_generated_yet"}
                payload["read_only"] = True
                payload["live_execution_disabled"] = True
                self._send_json(200, payload, head_only=head_only)
                return

            if raw_path == "/api/digest":
                data = _read_json_file((resolved_base / DIGEST_REL).resolve())
                if data is None:
                    self._send_json(200, {"status": "not_generated_yet"}, head_only=head_only)
                    return
                self._send_json(200, data, head_only=head_only)
                return

            if raw_path == "/api/forward":
                data = _read_json_file((resolved_base / FORWARD_REL).resolve())
                if data is None:
                    self._send_json(200, {"status": "not_generated_yet"}, head_only=head_only)
                    return
                self._send_json(200, data, head_only=head_only)
                return

            if raw_path == "/api/ml1":
                data = _read_json_file((resolved_base / ML1_REL).resolve())
                if data is None:
                    self._send_json(200, {"status": "not_generated_yet"}, head_only=head_only)
                    return
                self._send_json(200, data, head_only=head_only)
                return

            self._send_json(404, {"error": "not_found"}, head_only=head_only)

        def do_GET(self) -> None:
            self._handle_read(head_only=False)

        def do_HEAD(self) -> None:
            self._handle_read(head_only=True)

        def do_POST(self) -> None:
            self._reject_write()

        def do_PUT(self) -> None:
            self._reject_write()

        def do_DELETE(self) -> None:
            self._reject_write()

        def do_PATCH(self) -> None:
            self._reject_write()

        def do_OPTIONS(self) -> None:
            self._reject_write()

        def log_message(self, format: str, *args: Any) -> None:
            return

    return ThreadingHTTPServer((host, port), ReadOnlyDashboardHandler)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only local HTTP server for SG-ML-Otonom dashboard.")
    parser.add_argument("--host", type=str, default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--base-dir", type=Path, default=Path("."))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    server = create_server(args.host, args.port, base_dir=args.base_dir)
    host, port = server.server_address[:2]
    print(f"SG-ML-Otonom Read-Only Server listening on http://{host}:{port} (LIVE EXECUTION DISABLED)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
