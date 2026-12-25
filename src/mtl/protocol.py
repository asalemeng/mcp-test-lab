"""MCP 2025-11-25 message handling (ADR-0005). All protocol details live here."""
from __future__ import annotations

import json
from typing import Any

PROTOCOL_VERSION = "2025-11-25"
SUPPORTED_VERSIONS = (PROTOCOL_VERSION,)

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
REQUEST_TIMEOUT = -32001  # used by MCP SDKs for timed-out requests


def result(msg_id: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": payload}


def error(msg_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": msg_id, "error": err}


def initialize_result(server_name: str, version: str) -> dict[str, Any]:
    return {
        "protocolVersion": PROTOCOL_VERSION,
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": server_name, "version": version},
        "instructions": "MCP test lab: fake tools under test conditions.",
    }


def tool_listing(spec: Any) -> dict[str, Any]:
    """Map a ToolSpec to the tools/list shape, with honest annotations from its tag."""
    return {
        "name": spec.name,
        "description": spec.description,
        "inputSchema": spec.input_schema,
        "annotations": {
            "readOnlyHint": spec.tag in ("read", "confirm"),
            "destructiveHint": spec.tag == "destructive",
            "idempotentHint": spec.tag in ("read", "confirm"),
            "openWorldHint": spec.tag == "external_send",
        },
    }


def tool_result(payload: Any, is_error: bool = False) -> dict[str, Any]:
    if isinstance(payload, str):
        return {"content": [{"type": "text", "text": payload}], "isError": is_error}
    out = {"content": [{"type": "text", "text": json.dumps(payload, sort_keys=True)}], "isError": is_error}
    if isinstance(payload, dict) and not is_error:
        out["structuredContent"] = payload
    return out
