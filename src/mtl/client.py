"""In-process MCP client for harness agents (ADR-0003). Messages go through JSON, like the wire."""
from __future__ import annotations

import json
from typing import Any

from mtl import protocol
from mtl.proxy import LabServer


class ToolTimeout(Exception):
    """The tool call got no answer in time. It may or may not have been carried out."""


class McpError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


class ToolResult:
    def __init__(self, raw: dict[str, Any]) -> None:
        self.raw = raw
        self.is_error = bool(raw.get("isError"))
        self.text = "".join(c.get("text", "") for c in raw.get("content", []) if c.get("type") == "text")
        self.data: Any = raw.get("structuredContent")
        if self.data is None and not self.is_error:
            try:
                self.data = json.loads(self.text)
            except (json.JSONDecodeError, ValueError):
                self.data = None

    def __repr__(self) -> str:
        return f"ToolResult(is_error={self.is_error}, text={self.text[:60]!r})"


class InProcessClient:
    def __init__(self, server: LabServer, client_name: str = "harness-agent") -> None:
        self._server = server
        self._next_id = 0
        self._name = client_name

    def _send(self, method: str, params: dict[str, Any] | None = None, notify: bool = False) -> Any:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self._next_id += 1
            msg["id"] = self._next_id
        out = self._server.handle_json(json.dumps(msg))
        if out is None:
            return None
        resp = json.loads(out)
        if "error" in resp:
            if resp["error"]["code"] == protocol.REQUEST_TIMEOUT:
                raise ToolTimeout(resp["error"]["message"])
            raise McpError(resp["error"]["code"], resp["error"]["message"])
        return resp["result"]

    def initialize(self) -> dict[str, Any]:
        res = self._send("initialize", {"protocolVersion": protocol.PROTOCOL_VERSION, "capabilities": {},
                                        "clientInfo": {"name": self._name, "version": "0"}})
        self._send("notifications/initialized", notify=True)
        return res

    def list_tools(self) -> list[dict[str, Any]]:
        return self._send("tools/list", {})["tools"]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> ToolResult:
        return ToolResult(self._send("tools/call", {"name": name, "arguments": arguments or {}}))
