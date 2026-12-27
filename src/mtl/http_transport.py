"""Streamable HTTP transport for MCP 2025-11-25 (ADR-0005, ADR-0007). Standard library only.

One MCP endpoint (default /mcp). POST carries one JSON-RPC message; requests get one JSON object
(or, with sse=True, a one-event SSE stream); notifications and responses get 202. The server
assigns an MCP-Session-Id at initialize and checks it, the MCP-Protocol-Version header and the
Origin header on every later request. GET returns 405 (no server-initiated stream); DELETE ends
the session.
"""
from __future__ import annotations

import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import urlsplit

from mtl import protocol
from mtl.proxy import LabServer

SESSION_HEADER = "MCP-Session-Id"
VERSION_HEADER = "MCP-Protocol-Version"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
MAX_BODY = 4 * 1024 * 1024


class HttpLab:
    """Wraps a LabServer with session handling. Thread-safe: one message at a time."""

    def __init__(self, lab: LabServer, path: str = "/mcp", sse: bool = False,
                 allowed_origins: set[str] | None = None,
                 after_message: Callable[[], None] | None = None) -> None:
        self.lab = lab
        self.after_message = after_message or (lambda: None)
        self.path = path
        self.sse = sse
        self.allowed_origins = allowed_origins or set()
        self.sessions: dict[str, str] = {}  # id -> negotiated version
        self.ended: set[str] = set()
        self.lock = threading.Lock()
        self.events = 0
        self.http_log: list[dict[str, Any]] = []  # transport-level rejections, for the record

    def origin_ok(self, origin: str | None) -> bool:
        if origin is None:
            return True  # non-browser clients send none
        if origin in self.allowed_origins:
            return True
        host = urlsplit(origin).hostname
        return host in LOCAL_HOSTS

    def reject(self, status: int, reason: str, msg_id: Any = None, code: int = protocol.INVALID_REQUEST
               ) -> tuple[int, dict[str, str], bytes]:
        self.http_log.append({"status": status, "reason": reason})
        body = json.dumps(protocol.error(msg_id, code, reason)).encode()
        return status, {"Content-Type": "application/json"}, body

    def post(self, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
        accept = headers.get("accept", "")
        if "application/json" not in accept or "text/event-stream" not in accept:
            return self.reject(406, "Accept must list application/json and text/event-stream")
        try:
            msg = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return self.reject(400, "parse error", code=protocol.PARSE_ERROR)
        if not isinstance(msg, dict):
            return self.reject(400, "body must be a single JSON-RPC message (no batches)")

        is_init = msg.get("method") == "initialize"
        sid = headers.get(SESSION_HEADER.lower())
        if not is_init:
            if not sid:
                return self.reject(400, f"missing {SESSION_HEADER} header", msg.get("id"))
            if sid in self.ended or sid not in self.sessions:
                return self.reject(404, "unknown or ended session", msg.get("id"))
            version = headers.get(VERSION_HEADER.lower())
            if version is not None and version not in protocol.SUPPORTED_VERSIONS:
                return self.reject(400, f"unsupported {VERSION_HEADER}: {version}", msg.get("id"))

        # A JSON-RPC response or notification from the client: accept with 202, no body.
        if "method" not in msg or "id" not in msg:
            with self.lock:
                self.lab.handle(msg)
            return 202, {}, b""

        with self.lock:
            out = self.lab.handle(msg)
        out_headers: dict[str, str] = {}
        if is_init and out and "result" in out:
            sid = secrets.token_urlsafe(24)
            self.sessions[sid] = out["result"]["protocolVersion"]
            out_headers[SESSION_HEADER] = sid
        if self.sse:
            self.events += 1
            data = f"id: {self.events}\nevent: message\ndata: {json.dumps(out)}\n\n".encode()
            out_headers["Content-Type"] = "text/event-stream"
            out_headers["Cache-Control"] = "no-cache"
            return 200, out_headers, data
        out_headers["Content-Type"] = "application/json"
        return 200, out_headers, json.dumps(out).encode()

    def delete(self, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        sid = headers.get(SESSION_HEADER.lower())
        if not sid or sid not in self.sessions or sid in self.ended:
            return self.reject(404, "unknown or ended session")
        self.ended.add(sid)
        return 204, {}, b""


def make_handler(app: HttpLab) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "mcp-test-lab"
        protocol_version = "HTTP/1.1"

        def log_message(self, *args: Any) -> None:  # keep stdout clean
            pass

        def _send(self, status: int, headers: dict[str, str], body: bytes) -> None:
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _headers(self) -> dict[str, str]:
            return {k.lower(): v for k, v in self.headers.items()}

        def _guard(self) -> bool:
            if urlsplit(self.path).path != app.path:
                self._send(*app.reject(404, "not the MCP endpoint"))
                return False
            if not app.origin_ok(self.headers.get("Origin")):
                self._send(*app.reject(403, "Origin not allowed"))
                return False
            return True

        def do_POST(self) -> None:  # noqa: N802
            if not self._guard():
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._send(*app.reject(413, "request too large"))
                return
            self._send(*app.post(self._headers(), self.rfile.read(length)))
            app.after_message()

        def do_GET(self) -> None:  # noqa: N802
            if self._guard():
                self._send(405, {"Allow": "POST, DELETE"}, b"")

        def do_DELETE(self) -> None:  # noqa: N802
            if self._guard():
                self._send(*app.delete(self._headers()))

    return Handler


class HttpServerThread:
    """Runs the HTTP transport in a background thread. Port 0 picks a free port."""

    def __init__(self, app: HttpLab, host: str = "127.0.0.1", port: int = 0) -> None:
        self.app = app
        self.httpd = ThreadingHTTPServer((host, port), make_handler(app))
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        host, port = self.httpd.server_address[:2]
        return f"http://{host}:{port}{self.app.path}"

    def __enter__(self) -> "HttpServerThread":
        self.thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def serve_forever(app: HttpLab, host: str, port: int, on_ready: Callable[[str], None]) -> None:
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    h, p = httpd.server_address[:2]
    on_ready(f"http://{h}:{p}{app.path}")
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
