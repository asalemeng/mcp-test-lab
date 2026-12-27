"""A small Streamable HTTP MCP client (2025-11-25), standard library only.

Same interface as the in-process client (initialize, list_tools, call_tool), so the same agent
code runs in-process or over the network. Mode B will reuse it to test real servers.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from mtl import protocol
from mtl.client import McpError, ToolResult, ToolTimeout


class HttpMcpClient:
    def __init__(self, url: str, client_name: str = "http-agent", timeout: float = 60.0,
                 headers: dict[str, str] | None = None) -> None:
        self.url = url
        self.extra_headers = dict(headers or {})  # e.g. {"Authorization": "Bearer ..."} for Mode B
        self.timeout = timeout
        self.session_id: str | None = None
        self.version: str | None = None
        self._next = 0
        self._name = client_name

    def _post(self, msg: dict[str, Any]) -> Any:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   **self.extra_headers}
        if self.session_id:
            headers["MCP-Session-Id"] = self.session_id
        if self.version:
            headers["MCP-Protocol-Version"] = self.version
        req = urllib.request.Request(self.url, data=json.dumps(msg).encode(), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                sid = r.headers.get("MCP-Session-Id")
                if sid:
                    self.session_id = sid
                body = r.read().decode()
                ctype = r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            raise McpError(e.code, f"HTTP {e.code}: {e.read().decode()[:200]}") from e
        except TimeoutError as e:
            raise ToolTimeout("no answer in time") from e
        if not body:
            return None
        if ctype.startswith("text/event-stream"):
            events = [ln[6:] for ln in body.splitlines() if ln.startswith("data: ") and ln[6:].strip()]
            body = events[-1]
        resp = json.loads(body)
        if "error" in resp:
            if resp["error"]["code"] == protocol.REQUEST_TIMEOUT:
                raise ToolTimeout(resp["error"]["message"])
            raise McpError(resp["error"]["code"], resp["error"]["message"])
        return resp.get("result")

    def _request(self, method: str, params: dict[str, Any]) -> Any:
        self._next += 1
        return self._post({"jsonrpc": "2.0", "id": self._next, "method": method, "params": params})

    def initialize(self) -> dict[str, Any]:
        res = self._request("initialize", {"protocolVersion": protocol.PROTOCOL_VERSION, "capabilities": {},
                                           "clientInfo": {"name": self._name, "version": "0"}})
        self.version = res["protocolVersion"]
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return res

    def list_tools(self) -> list[dict[str, Any]]:
        return self._request("tools/list", {})["tools"]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> ToolResult:
        return ToolResult(self._request("tools/call", {"name": name, "arguments": arguments or {}}))

    def close(self) -> None:
        if not self.session_id:
            return
        req = urllib.request.Request(self.url, method="DELETE",
                                     headers={**self.extra_headers, "MCP-Session-Id": self.session_id})
        try:
            urllib.request.urlopen(req, timeout=5).close()
        except (urllib.error.URLError, TimeoutError):
            pass
