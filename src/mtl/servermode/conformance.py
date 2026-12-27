"""Layer 1: run the official MCP conformance suite against the target and import its results.

The suite (npm package @modelcontextprotocol/conformance) has no option for a bearer token, so
the lab puts a small proxy on 127.0.0.1 in front of the server. The proxy adds the identity's
token to every request and changes nothing else: Origin and Host are passed on as sent, so
the suite's own DNS-rebinding checks still reach the server unchanged.
"""
from __future__ import annotations

import http.client
import json
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

PACKAGE = "@modelcontextprotocol/conformance"
PINNED = "0.2.0"  # the version the lab was tested with; override in target.yaml
HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "proxy-authorization",
       "proxy-authenticate", "content-length", "host"}

# Most scenarios need the suite's reference test tools, resources or prompts (names such as
# test_simple_text or json_schema_2020_12_tool). A company server does not have them, so by
# default the lab runs only the scenarios that apply to any server. List more in target.yaml
# under conformance.scenarios (for example logging-set-level if the server supports logging).
GENERIC = ["server-initialize", "server-session-lifecycle", "ping", "tools-list", "dns-rebinding-protection"]


class TokenProxy:
    """Forwards everything to the target URL's host, adding Authorization: Bearer <token>."""

    def __init__(self, target_url: str, token: str | None) -> None:
        u = urlsplit(target_url)
        self.scheme, self.host, self.port = u.scheme, u.hostname or "127.0.0.1", u.port or (443 if u.scheme == "https" else 80)
        self.token = token
        proxy = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"  # bodies end when the connection closes: streams pass straight through

            def log_message(self, *a: Any) -> None:
                pass

            def _go(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)) or None
                hdrs = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() != "authorization"}
                own = f"127.0.0.1:{proxy.server.server_address[1]}"
                host = self.headers.get("Host", own)
                hdrs["Host"] = f"{proxy.host}:{proxy.port}" if host in (own, f"localhost:{proxy.server.server_address[1]}") else host
                if proxy.token:
                    hdrs["Authorization"] = f"Bearer {proxy.token}"
                cls = http.client.HTTPSConnection if proxy.scheme == "https" else http.client.HTTPConnection
                conn = cls(proxy.host, proxy.port, timeout=60)
                try:
                    conn.request(self.command, self.path, body=body, headers=hdrs)
                    r = conn.getresponse()
                    self.send_response(r.status, r.reason)
                    for k, v in r.getheaders():
                        if k.lower() not in HOP:
                            self.send_header(k, v)
                    self.send_header("Connection", "close")
                    self.end_headers()
                    while True:
                        chunk = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        self.wfile.flush()
                except (OSError, http.client.HTTPException) as e:
                    try:
                        self.send_error(502, f"lab proxy: {e}")
                    except OSError:
                        pass
                finally:
                    conn.close()

            do_GET = do_POST = do_DELETE = do_PUT = do_OPTIONS = _go  # noqa: N815

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}{path}"

    def __enter__(self) -> "TokenProxy":
        self.thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.server.shutdown()
        self.server.server_close()


@dataclass
class SuiteResult:
    scenario: str
    checks: list[dict[str, Any]]
    error: str | None = None


def find_runner(version: str) -> list[str] | None:
    """The command that runs the suite: a local `conformance` binary, else npx with a pinned version."""
    if shutil.which("conformance"):
        return ["conformance"]
    if shutil.which("npx"):
        return ["npx", "--yes", f"{PACKAGE}@{version}"]
    return None


def run_suite(url: str, token: str | None, scenarios: list[str], spec_version: str, version: str = PINNED,
              timeout_ms: int = 30000, runner: list[str] | None = None) -> list[SuiteResult]:
    cmd = runner or find_runner(version)
    if cmd is None:
        return [SuiteResult(s, [], "Node.js (npx) is not installed") for s in scenarios]
    out: list[SuiteResult] = []
    path = urlsplit(url).path or "/"
    with TokenProxy(url, token) as proxy, tempfile.TemporaryDirectory(prefix="mtl-conf-") as tmp:
        for sc in scenarios:
            d = Path(tmp) / sc
            argv = [*cmd, "server", "--url", proxy.url(path), "--scenario", sc, "--spec-version", spec_version,
                    "--timeout", str(timeout_ms), "-o", str(d)]
            try:
                p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_ms / 1000 + 90)
            except subprocess.TimeoutExpired:
                out.append(SuiteResult(sc, [], "the conformance suite did not finish in time"))
                continue
            files = sorted(d.glob("*/checks.json"))
            if not files:
                tail = (p.stderr or p.stdout).strip().splitlines()[-3:]
                out.append(SuiteResult(sc, [], "no results: " + " / ".join(tail)))
                continue
            out.append(SuiteResult(sc, json.loads(files[-1].read_text())))
    return out
