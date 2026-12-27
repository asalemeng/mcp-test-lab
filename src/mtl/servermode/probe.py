"""Raw HTTP probes against a server under test. Every exchange is kept as evidence, tokens hidden."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

ACCEPT = "application/json, text/event-stream"
_TOKEN_Q = re.compile(r"(access_token=)[^&\s]+")
_BEARER = re.compile(r"(Bearer )\S+")


def redact(text: str) -> str:
    return _BEARER.sub(r"\1***", _TOKEN_Q.sub(r"\1***", text))


@dataclass
class Exchange:
    method: str
    url: str
    request_headers: dict[str, str]
    request_body: Any
    status: int
    headers: dict[str, str]
    body: str
    data: Any = None

    @property
    def result(self) -> Any:
        return self.data.get("result") if isinstance(self.data, dict) else None

    @property
    def error(self) -> Any:
        return self.data.get("error") if isinstance(self.data, dict) else None

    def evidence(self) -> dict[str, Any]:
        hdrs = {k: redact(v) for k, v in self.request_headers.items() if k.lower() != "content-type"}
        keep = {k: v for k, v in self.headers.items()
                if k.lower() in ("www-authenticate", "mcp-session-id", "content-type", "allow")}
        if "MCP-Session-Id" in keep:
            keep["MCP-Session-Id"] = "***"
        return {"request": {"method": self.method, "url": redact(self.url), "headers": hdrs,
                            "body": self.request_body},
                "response": {"status": self.status, "headers": keep, "body": redact(self.body[:800])}}


def _decode(body: str, ctype: str) -> Any:
    if not body:
        return None
    if ctype.startswith("text/event-stream"):
        data = [ln[6:] for ln in body.splitlines() if ln.startswith("data: ") and ln[6:].strip()]
        body = data[-1] if data else ""
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


def http(method: str, url: str, headers: dict[str, str] | None = None, body: Any = None,
         timeout: float = 15.0) -> Exchange:
    h = {"Accept": ACCEPT, **(headers or {})}
    data = None
    if body is not None:
        h["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, rh, text = r.status, dict(r.headers), r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        status, rh, text = e.code, dict(e.headers), e.read().decode(errors="replace")
    return Exchange(method, url, h, body, status, rh, text, _decode(text, rh.get("Content-Type", "")))


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                   "clientInfo": {"name": "mcp-test-lab", "version": "mode-b"}}}


@dataclass
class Session:
    """An initialized MCP session for one identity."""
    url: str
    token: str | None
    session_id: str | None = None
    version: str | None = None
    server_info: dict[str, Any] = field(default_factory=dict)
    _id: int = 1

    def headers(self, with_session: bool = True) -> dict[str, str]:
        h: dict[str, str] = {}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        if with_session and self.session_id:
            h["MCP-Session-Id"] = self.session_id
        if with_session and self.version:
            h["MCP-Protocol-Version"] = self.version
        return h

    def open(self) -> Exchange:
        ex = http("POST", self.url, self.headers(False), INIT)
        sid = ex.headers.get("MCP-Session-Id") or ex.headers.get("Mcp-Session-Id")
        if ex.status == 200 and ex.result:
            self.session_id, self.version = sid, ex.result.get("protocolVersion")
            self.server_info = ex.result.get("serverInfo", {})
            http("POST", self.url, self.headers(), {"jsonrpc": "2.0", "method": "notifications/initialized"})
        return ex

    def request(self, method: str, params: dict[str, Any]) -> Exchange:
        self._id += 1
        return http("POST", self.url, self.headers(), {"jsonrpc": "2.0", "id": self._id, "method": method,
                                                       "params": params})

    def call(self, tool: str, args: dict[str, Any]) -> Exchange:
        return self.request("tools/call", {"name": tool, "arguments": args})

    def close(self) -> None:
        if self.session_id:
            try:
                http("DELETE", self.url, self.headers())
            except OSError:
                pass
