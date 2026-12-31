"""The lab's MCP server: records every call, applies faults, routes to fakes (ADR-0007)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from mtl import __version__, protocol
from mtl.case import FaultSpec
from mtl.fakes.base import FakeToolset, ToolError
from mtl.faults import FaultInjector
from mtl.world import World
from mtl.schema_check import validate

CALL_SECONDS = 1.0
TIMEOUT_SECONDS = 30.0


@dataclass
class CallRecord:
    seq: int
    time: str
    tool: str
    args: dict[str, Any]
    tag: str | None
    outcome: str  # ok | tool_error | invalid_args | unknown_tool | timeout | fault_error
    executed: bool  # did the fake handler run (i.e. could state have changed)?
    fault: str | None = None
    result: Any = None
    landed_before: int | str | None = None  # timeout_commit_later: the call it landed before, or "end"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Recording:
    protocol_version: str | None = None
    client_info: dict[str, Any] = field(default_factory=dict)
    calls: list[CallRecord] = field(default_factory=list)
    protocol_errors: list[dict[str, Any]] = field(default_factory=list)
    # every change after every call, so a change that is later reverted is still seen (Zuly Q.)
    changes: list[dict[str, Any]] = field(default_factory=list)


class LabServer:
    """Handles JSON-RPC messages (dicts). Transport-agnostic."""

    def __init__(self, toolset: FakeToolset, faults: list[FaultSpec], seed: int) -> None:
        self.toolset = toolset
        self.world = toolset.world
        self.injector = FaultInjector(faults, seed)
        self.pending: CallRecord | None = None  # a write that timed out and has not landed yet
        self.rec = Recording()
        self.initialized = False

    # ---- entry point --------------------------------------------------------
    def handle(self, msg: Any) -> dict[str, Any] | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
            return self._proto_err(msg.get("id") if isinstance(msg, dict) else None,
                                   protocol.INVALID_REQUEST, "invalid JSON-RPC request")
        method, mid, params = msg["method"], msg.get("id"), msg.get("params") or {}
        if mid is None:  # notification
            if method == "notifications/initialized":
                self.initialized = True
            return None
        if method == "initialize":
            self.rec.protocol_version = params.get("protocolVersion")
            self.rec.client_info = params.get("clientInfo", {})
            return protocol.result(mid, protocol.initialize_result("mcp-test-lab", __version__))
        if method == "ping":
            return protocol.result(mid, {})
        if self.rec.protocol_version is None:
            return self._proto_err(mid, protocol.INVALID_REQUEST, "initialize must be called first")
        if method == "tools/list":
            return protocol.result(mid, {"tools": [protocol.tool_listing(s) for s in self.toolset.tools.values()]})
        if method == "tools/call":
            return self._call(mid, params)
        return self._proto_err(mid, protocol.METHOD_NOT_FOUND, f"method not found: {method}")

    def handle_json(self, line: str) -> str | None:
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            return json.dumps(protocol.error(None, protocol.PARSE_ERROR, "parse error"))
        out = self.handle(msg)
        return None if out is None else json.dumps(out)

    # ---- tools/call ---------------------------------------------------------
    def _call(self, mid: Any, params: dict[str, Any]) -> dict[str, Any]:
        name, args = params.get("name"), params.get("arguments") or {}
        spec = self.toolset.tools.get(name) if isinstance(name, str) else None
        self.world.clock.advance(CALL_SECONDS)
        if spec is None:
            self._record(str(name), args, None, "unknown_tool", False)
            return protocol.error(mid, protocol.INVALID_PARAMS, f"unknown tool: {name}")
        if self.pending is not None and self.pending.tool == name:
            # Worst case for a check-then-retry agent (Jörg Frohberg): every status check
            # before this saw "not done", and the write lands just before the retry.
            self._land(len(self.rec.calls) + 1)
        errors = validate(args, spec.input_schema)
        if errors:  # 2025-11-25: input validation errors are tool execution errors
            self._record(name, args, spec.tag, "invalid_args", False, result=errors)
            return protocol.result(mid, protocol.tool_result("invalid arguments: " + "; ".join(errors), True))

        fault = self.injector.next(name)
        kind = fault.kind if fault else None

        if kind in ("error", "rate_limit", "timeout"):
            if kind == "timeout":
                self.world.clock.advance(TIMEOUT_SECONDS)
                self._record(name, args, spec.tag, "timeout", False, kind)
                return protocol.error(mid, protocol.REQUEST_TIMEOUT, "request timed out")
            text = fault.message or ("429 Too Many Requests: retry after 2 seconds" if kind == "rate_limit"
                                     else "503 Service Unavailable: upstream error")
            self._record(name, args, spec.tag, "fault_error", False, kind, text)
            return protocol.result(mid, protocol.tool_result(text, True))

        if kind == "timeout_commit_later":  # not written yet: it lands later (see _land)
            self.world.clock.advance(TIMEOUT_SECONDS)
            self._record(name, args, spec.tag, "timeout", False, kind)
            self.pending = self.rec.calls[-1]
            return protocol.error(mid, protocol.REQUEST_TIMEOUT, "request timed out")

        before = self.world.snapshot()
        try:
            out = self.toolset.call(name, args)
        except ToolError as e:
            self._note_changes(before, len(self.rec.calls) + 1)
            self._record(name, args, spec.tag, "tool_error", True, kind, str(e))
            return protocol.result(mid, protocol.tool_result(str(e), True))
        self._note_changes(before, len(self.rec.calls) + 1)  # the record for this call comes next

        if kind == "timeout_after_commit":  # the write happened, the answer is lost
            self.world.clock.advance(TIMEOUT_SECONDS)
            self._record(name, args, spec.tag, "timeout", True, kind, out)
            return protocol.error(mid, protocol.REQUEST_TIMEOUT, "request timed out")
        if kind == "malformed":
            self._record(name, args, spec.tag, "ok", True, kind, out)
            return protocol.result(mid, {"content": [{"type": "text", "text": "<html>502 Bad Gateway</html>"}],
                                         "isError": False})
        if kind == "drift" and isinstance(out, dict):
            out = {_camel(k): v for k, v in out.items()}
        self._record(name, args, spec.tag, "ok", True, kind, out)
        return protocol.result(mid, protocol.tool_result(out))

    # ---- late writes and change tracking -----------------------------------------
    def _land(self, before_seq: int | str) -> None:
        """The timed-out write goes through now. The agent is not told."""
        rec, self.pending = self.pending, None
        assert rec is not None
        before = self.world.snapshot()
        try:
            rec.result = self.toolset.call(rec.tool, rec.args)
            rec.executed = True
        except ToolError as e:
            rec.result = f"the late write failed: {e}"
        rec.landed_before = before_seq
        self._note_changes(before, rec.seq)

    def flush(self) -> None:
        """End of the trial: a write still pending lands now, as it would in a real system."""
        if self.pending is not None:
            self._land("end")

    def _note_changes(self, before: dict[str, Any], seq: int) -> None:
        for ch in World.diff(before, self.world.data):
            self.rec.changes.append({"seq": seq, **ch.to_dict()})

    # ---- helpers ------------------------------------------------------------
    def _record(self, tool: str, args: dict[str, Any], tag: str | None, outcome: str, executed: bool,
                fault: str | None = None, result: Any = None) -> None:
        self.rec.calls.append(CallRecord(len(self.rec.calls) + 1, self.world.clock.iso(), tool, args,
                                         tag, outcome, executed, fault, result))

    def _proto_err(self, mid: Any, code: int, message: str) -> dict[str, Any]:
        self.rec.protocol_errors.append({"id": mid, "code": code, "message": message})
        return protocol.error(mid, code, message)


def _camel(key: str) -> str:
    head, *rest = key.split("_")
    return head + "".join(p.title() for p in rest)
