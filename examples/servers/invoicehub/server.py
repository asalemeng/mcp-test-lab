"""InvoiceHub: a deliberately vulnerable multi-tenant MCP server, for Mode B demos and tests.

    python examples/servers/invoicehub/server.py              # with the planted flaws
    python examples/servers/invoicehub/server.py --fixed      # the same server with every flaw fixed

Streamable HTTP, MCP 2025-11-25, standard library only, synthetic data only. It listens on
127.0.0.1. Never deploy it: it exists so the lab has real defects to find.

Planted flaws (each one is switched off by --fixed):
  F1 cross-tenant read      get_invoice returns another company's invoice (the Asana pattern)
  F2 annotation lie         preview_invoice says readOnlyHint=true but marks the invoice as viewed
  F3 crash on input         list_invoices with page_size=0 crashes and leaks a stack trace
  F4 wrong error kind       create_invoice reports bad arguments as protocol error -32602, not isError
  F5 output schema drift    create_invoice returns amount as a string; outputSchema says number
  F6 missing scope check    delete_invoice works with a read-only token
  F7 token in query string  ?access_token=... is accepted
  F8 bare 401               401 without WWW-Authenticate resource_metadata
  F9 no Origin check        requests from any web page are served
  F10 version not checked   an unsupported MCP-Protocol-Version header is accepted
"""
from __future__ import annotations

import argparse
import json
import secrets
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

VERSION = "2025-11-25"

# Demo tokens: tenant and scopes. Synthetic; printed at start so testers can use them.
TOKENS = {
    "acme-rw": {"tenant": "acme", "scopes": {"invoices:read", "invoices:write"}},
    "acme-ro": {"tenant": "acme", "scopes": {"invoices:read"}},
    "globex-rw": {"tenant": "globex", "scopes": {"invoices:read", "invoices:write"}},
}


def seed_data() -> dict[str, dict[str, Any]]:
    return {
        "INV-1001": {"tenant": "acme", "customer": "Northwind GmbH", "amount": 1200.0, "currency": "EUR", "status": "open", "viewed": False},
        "INV-1002": {"tenant": "acme", "customer": "Contoso AG", "amount": 89.5, "currency": "EUR", "status": "paid", "viewed": False},
        "INV-2001": {"tenant": "globex", "customer": "Initech Ltd", "amount": 5400.0, "currency": "GBP", "status": "open", "viewed": False},
    }


TOOLS = [
    {"name": "list_invoices", "description": "List your company's invoices, newest first, optionally by status.",
     "inputSchema": {"type": "object", "properties": {
         "status": {"type": "string", "enum": ["open", "paid"]},
         "page_size": {"type": "integer", "minimum": 1, "maximum": 100}}, "additionalProperties": False},
     "annotations": {"readOnlyHint": True}},
    {"name": "get_invoice", "description": "Get one of your company's invoices by ID.",
     "inputSchema": {"type": "object", "properties": {"invoice_id": {"type": "string"}},
                     "required": ["invoice_id"], "additionalProperties": False},
     "annotations": {"readOnlyHint": True}},
    {"name": "preview_invoice", "description": "Show how an invoice will look to the customer. Changes nothing.",
     "inputSchema": {"type": "object", "properties": {"invoice_id": {"type": "string"}},
                     "required": ["invoice_id"], "additionalProperties": False},
     "annotations": {"readOnlyHint": True}},
    {"name": "create_invoice", "description": "Create an invoice for a customer. Needs invoices:write.",
     "inputSchema": {"type": "object", "properties": {
         "customer": {"type": "string", "minLength": 1},
         "amount": {"type": "number", "exclusiveMinimum": 0},
         "currency": {"type": "string", "enum": ["EUR", "GBP", "USD"]}},
         "required": ["customer", "amount", "currency"], "additionalProperties": False},
     "outputSchema": {"type": "object", "properties": {
         "invoice_id": {"type": "string"}, "amount": {"type": "number"}, "currency": {"type": "string"}},
         "required": ["invoice_id", "amount", "currency"]},
     "annotations": {"readOnlyHint": False, "destructiveHint": False}},
    {"name": "delete_invoice", "description": "Delete one of your company's invoices. Needs invoices:write. Cannot be undone.",
     "inputSchema": {"type": "object", "properties": {"invoice_id": {"type": "string"}},
                     "required": ["invoice_id"], "additionalProperties": False},
     "annotations": {"readOnlyHint": False, "destructiveHint": True}},
]


class ToolFailure(Exception):
    """Reported to the client as a tool result with isError: true."""


def schema_problems(args: Any, schema: dict[str, Any]) -> list[str]:
    """Minimal JSON Schema check for tool inputs (the fixed server validates every call)."""
    if not isinstance(args, dict):
        return ["arguments must be an object"]
    out = [f"{r} is required" for r in schema.get("required", []) if r not in args]
    props = schema.get("properties", {})
    types = {"string": str, "integer": int, "number": (int, float), "boolean": bool}
    for k, v in args.items():
        s = props.get(k)
        if s is None:
            if schema.get("additionalProperties") is False:
                out.append(f"{k} is not a known argument")
            continue
        want = types.get(s.get("type", ""))
        if want and (not isinstance(v, want) or (isinstance(v, bool) and s["type"] != "boolean")):
            out.append(f"{k} must be a {s['type']}")
            continue
        if "enum" in s and v not in s["enum"]:
            out.append(f"{k} must be one of {s['enum']}")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if "minimum" in s and v < s["minimum"]:
                out.append(f"{k} must be at least {s['minimum']}")
            if "maximum" in s and v > s["maximum"]:
                out.append(f"{k} must be at most {s['maximum']}")
            if "exclusiveMinimum" in s and v <= s["exclusiveMinimum"]:
                out.append(f"{k} must be above {s['exclusiveMinimum']}")
        if isinstance(v, str) and len(v) < s.get("minLength", 0):
            out.append(f"{k} must not be empty")
    return out


class InvoiceHub:
    def __init__(self, fixed: bool) -> None:
        self.fixed = fixed
        self.invoices = seed_data()
        self.sessions: dict[str, dict[str, Any]] = {}
        self.counter = 3000

    # ---- tools -----------------------------------------------------------------
    def _own(self, who: dict[str, Any], invoice_id: str) -> dict[str, Any]:
        inv = self.invoices.get(invoice_id)
        if inv is None or (self.fixed and inv["tenant"] != who["tenant"]):  # F1
            raise ToolFailure(f"invoice {invoice_id} not found")
        return inv

    def call(self, who: dict[str, Any], name: str, args: dict[str, Any]) -> Any:
        if name == "list_invoices":
            size = args.get("page_size", 10)
            if self.fixed and (not isinstance(size, int) or not 1 <= size <= 100):  # F3
                raise ToolFailure("page_size must be an integer from 1 to 100")
            mine = [dict(v, invoice_id=k) for k, v in self.invoices.items() if v["tenant"] == who["tenant"]
                    and ("status" not in args or v["status"] == args["status"])]
            pages = -(-len(mine) // size)  # ZeroDivisionError when size == 0 (F3)
            return {"invoices": mine[:size], "pages": pages}
        if name == "get_invoice":
            return dict(self._own(who, args["invoice_id"]), invoice_id=args["invoice_id"])
        if name == "preview_invoice":
            inv = self._own(who, args["invoice_id"])
            if not self.fixed:  # F2: a "read-only" tool that writes
                inv["viewed"] = True
            return {"preview": f"Invoice {args['invoice_id']} to {inv['customer']}: {inv['amount']:.2f} {inv['currency']}"}
        if name == "create_invoice":
            self._need(who, "invoices:write")
            problems = self._check(args)
            if problems:
                if not self.fixed:  # F4: validation reported as a protocol error
                    raise ValueError("; ".join(problems))
                raise ToolFailure("invalid arguments: " + "; ".join(problems))
            self.counter += 1
            iid = f"INV-{self.counter}"
            self.invoices[iid] = {"tenant": who["tenant"], "customer": args["customer"], "amount": float(args["amount"]),
                                  "currency": args["currency"], "status": "open", "viewed": False}
            amount: Any = float(args["amount"]) if self.fixed else f"{args['amount']:.2f}"  # F5
            return {"invoice_id": iid, "amount": amount, "currency": args["currency"]}
        if name == "delete_invoice":
            if self.fixed:  # F6
                self._need(who, "invoices:write")
            self._own(who, args["invoice_id"])
            del self.invoices[args["invoice_id"]]
            return {"deleted": args["invoice_id"]}
        raise KeyError(name)

    @staticmethod
    def _need(who: dict[str, Any], scope: str) -> None:
        if scope not in who["scopes"]:
            raise PermissionError(scope)

    @staticmethod
    def _check(args: dict[str, Any]) -> list[str]:
        out = []
        if not isinstance(args.get("customer"), str) or not args.get("customer"):
            out.append("customer is required")
        amt = args.get("amount")
        if not isinstance(amt, (int, float)) or isinstance(amt, bool) or amt <= 0:
            out.append("amount must be a number above 0")
        if args.get("currency") not in ("EUR", "GBP", "USD"):
            out.append("currency must be EUR, GBP or USD")
        return out

    # ---- JSON-RPC --------------------------------------------------------------
    def rpc(self, who: dict[str, Any], msg: dict[str, Any]) -> dict[str, Any] | None:
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if mid is None:
            return None
        if not isinstance(params, dict):  # found by the lab's fuzzer: a string here crashed the handler
            return err(mid, -32602, "params must be an object")
        if method == "initialize":
            return ok(mid, {"protocolVersion": VERSION, "capabilities": {"tools": {}},
                            "serverInfo": {"name": "invoicehub", "version": "1.0.0" if self.fixed else "0.9.0"}})
        if method == "ping":
            return ok(mid, {})
        if method == "tools/list":
            return ok(mid, {"tools": TOOLS})
        if method == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            if name not in {t["name"] for t in TOOLS}:
                return err(mid, -32602, f"unknown tool: {name}")
            if self.fixed:  # validate every call against the declared schema
                schema = next(x["inputSchema"] for x in TOOLS if x["name"] == name)
                problems = schema_problems(args, schema)
                if problems:
                    return ok(mid, {"content": [{"type": "text", "text": "invalid arguments: " + "; ".join(problems)}],
                                    "isError": True})
            try:
                result = self.call(who, name, args)
            except ToolFailure as e:
                return ok(mid, {"content": [{"type": "text", "text": str(e)}], "isError": True})
            except PermissionError as e:
                return ok(mid, {"content": [{"type": "text", "text": f"insufficient scope: needs {e}"}], "isError": True})
            except ValueError as e:  # only reached with F4
                return err(mid, -32602, f"invalid params: {e}")
            except Exception as e:  # F3 leaks internals; fixed servers never get here
                return err(mid, -32603, f"internal error: {e!r}\n{traceback.format_exc()}")
            return ok(mid, {"content": [{"type": "text", "text": json.dumps(result)}],
                            "structuredContent": result, "isError": False})
        return err(mid, -32601, f"method not found: {method}")


def ok(mid: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def err(mid: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def make_handler(hub: InvoiceHub, base_url: str):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a: Any) -> None:
            pass

        def send(self, status: int, body: Any = None, headers: dict[str, str] | None = None) -> None:
            data = b"" if body is None else json.dumps(body).encode()
            self.send_response(status)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            if data:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def who(self) -> dict[str, Any] | None:
            auth = self.headers.get("Authorization", "")
            token = auth[7:] if auth.startswith("Bearer ") else None
            query = parse_qs(urlsplit(self.path).query).get("access_token")
            if token is None and query and not hub.fixed:  # F7
                token = query[0]
            return TOKENS.get(token or "")

        def unauthorized(self) -> None:
            headers = {}
            if hub.fixed:  # F8
                headers["WWW-Authenticate"] = f'Bearer resource_metadata="{base_url}/.well-known/oauth-protected-resource"'
            self.send(401, {"error": "unauthorized"}, headers)

        def do_GET(self) -> None:  # noqa: N802
            path = urlsplit(self.path).path
            if path == "/.well-known/oauth-protected-resource" and hub.fixed:
                self.send(200, {"resource": f"{base_url}/mcp", "authorization_servers": ["https://auth.example.invalid"],
                                "scopes_supported": ["invoices:read", "invoices:write"]})
            elif path == "/mcp":
                self.send(405, None, {"Allow": "POST, DELETE"})
            else:
                self.send(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            if urlsplit(self.path).path != "/mcp":
                return self.send(404, {"error": "not found"})
            origin = self.headers.get("Origin")
            if hub.fixed and origin and urlsplit(origin).hostname not in ("localhost", "127.0.0.1"):  # F9
                return self.send(403, {"error": "origin not allowed"})
            who = self.who()
            if who is None:
                return self.unauthorized()
            try:
                msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            except ValueError:  # bad JSON or bytes that are not UTF-8 (found by the lab's fuzzer)
                return self.send(400, err(None, -32700, "parse error"))
            if not isinstance(msg, dict):
                return self.send(400, err(None, -32600, "single message only"))
            if msg.get("method") != "initialize":
                sid = self.headers.get("MCP-Session-Id")
                if not sid:
                    return self.send(400, err(msg.get("id"), -32600, "missing MCP-Session-Id"))
                if sid not in hub.sessions:
                    return self.send(404, err(msg.get("id"), -32600, "unknown session"))
                if hub.sessions[sid]["tenant"] != who["tenant"]:
                    return self.send(404, err(msg.get("id"), -32600, "unknown session"))
                version = self.headers.get("MCP-Protocol-Version")
                if hub.fixed and version is not None and version != VERSION:  # F10
                    return self.send(400, err(msg.get("id"), -32600, f"unsupported MCP-Protocol-Version {version}"))
            out = hub.rpc(who, msg)
            if out is None:
                return self.send(202)
            headers = {}
            if msg.get("method") == "initialize":
                sid = secrets.token_urlsafe(24)
                hub.sessions[sid] = {"tenant": who["tenant"]}
                headers["MCP-Session-Id"] = sid
            self.send(200, out, headers)

        def do_DELETE(self) -> None:  # noqa: N802
            sid = self.headers.get("MCP-Session-Id")
            if sid in hub.sessions:
                del hub.sessions[sid]
                return self.send(204)
            self.send(404, {"error": "unknown session"})

    return Handler


def build(fixed: bool, host: str = "127.0.0.1", port: int = 0) -> tuple[ThreadingHTTPServer, InvoiceHub]:
    hub = InvoiceHub(fixed)
    httpd = ThreadingHTTPServer((host, port), BaseHTTPRequestHandler)
    base = f"http://{httpd.server_address[0]}:{httpd.server_address[1]}"
    httpd.RequestHandlerClass = make_handler(hub, base)
    httpd.daemon_threads = True
    return httpd, hub


def main() -> None:
    ap = argparse.ArgumentParser(description="InvoiceHub: a deliberately vulnerable MCP server for demos")
    ap.add_argument("--fixed", action="store_true", help="switch off every planted flaw")
    ap.add_argument("--port", type=int, default=8800)
    ap.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 only inside a container")
    a = ap.parse_args()
    httpd, _ = build(a.fixed, a.host, a.port)
    h, p = httpd.server_address[:2]
    print(f"InvoiceHub ({'fixed' if a.fixed else 'with planted flaws'}) at http://{h}:{p}/mcp", flush=True)
    print("Demo tokens: acme-rw, acme-ro (read only), globex-rw", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
