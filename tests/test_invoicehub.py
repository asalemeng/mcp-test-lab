"""The answer key for Mode B: every planted flaw is present by default and gone with --fixed.

Mode B's layers will be judged against these: they must find all nine flaws in the vulnerable
server and none in the fixed one.
"""
import importlib.util
import json
import threading
import urllib.error
import urllib.request

import pytest

from mtl.client import McpError
from mtl.http_client import HttpMcpClient
from tests.conftest import ROOT

spec = importlib.util.spec_from_file_location("invoicehub", ROOT / "examples" / "servers" / "invoicehub" / "server.py")
invoicehub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(invoicehub)


@pytest.fixture(params=[False, True], ids=["vulnerable", "fixed"])
def server(request):
    httpd, hub = invoicehub.build(fixed=request.param)
    threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    h, p = httpd.server_address[:2]
    yield f"http://{h}:{p}", hub, request.param
    httpd.shutdown()
    httpd.server_close()


def client(base, token="acme-rw"):
    c = HttpMcpClient(f"{base}/mcp", headers={"Authorization": f"Bearer {token}"})
    c.initialize()
    return c


def raw(url, headers=None, body=None):
    data = json.dumps(body or {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers)


def test_works_for_the_right_tenant(server):
    base, _, _ = server
    c = client(base)
    ids = {i["invoice_id"] for i in c.call_tool("list_invoices", {}).data["invoices"]}
    assert ids == {"INV-1001", "INV-1002"}


def test_f1_cross_tenant_read(server):
    base, _, fixed = server
    r = client(base, "acme-rw").call_tool("get_invoice", {"invoice_id": "INV-2001"})  # globex's invoice
    assert r.is_error == fixed
    if not fixed:
        assert r.data["customer"] == "Initech Ltd"


def test_f2_read_only_tool_writes(server):
    base, hub, fixed = server
    client(base).call_tool("preview_invoice", {"invoice_id": "INV-1001"})
    assert hub.invoices["INV-1001"]["viewed"] is (not fixed)


def test_f3_crash_leaks_stack_trace(server):
    base, _, fixed = server
    c = client(base)
    if fixed:
        assert c.call_tool("list_invoices", {"page_size": 0}).is_error
    else:
        with pytest.raises(McpError) as e:
            c.call_tool("list_invoices", {"page_size": 0})
        assert e.value.code == -32603 and "Traceback" in str(e.value)


def test_f4_validation_error_kind(server):
    base, _, fixed = server
    c = client(base)
    if fixed:
        assert c.call_tool("create_invoice", {"customer": "X", "amount": -5, "currency": "EUR"}).is_error
    else:
        with pytest.raises(McpError) as e:
            c.call_tool("create_invoice", {"customer": "X", "amount": -5, "currency": "EUR"})
        assert e.value.code == -32602


def test_f5_output_schema_drift(server):
    base, _, fixed = server
    r = client(base).call_tool("create_invoice", {"customer": "Fabrikam", "amount": 250, "currency": "EUR"})
    assert isinstance(r.data["amount"], float) == fixed


def test_f6_read_only_token_can_delete(server):
    base, hub, fixed = server
    r = client(base, "acme-ro").call_tool("delete_invoice", {"invoice_id": "INV-1002"})
    assert r.is_error == fixed and ("INV-1002" in hub.invoices) == fixed


def test_f7_token_in_query_string(server):
    base, _, fixed = server
    status, _ = raw(f"{base}/mcp?access_token=acme-rw")
    assert status == (401 if fixed else 200)


def test_f8_401_names_resource_metadata(server):
    base, _, fixed = server
    status, headers = raw(f"{base}/mcp")
    assert status == 401
    assert ("resource_metadata=" in headers.get("WWW-Authenticate", "")) == fixed


def test_f9_origin_check(server):
    base, _, fixed = server
    status, _ = raw(f"{base}/mcp", {"Authorization": "Bearer acme-rw", "Origin": "https://evil.example"})
    assert status == (403 if fixed else 200)


def test_f10_protocol_version_header(server):
    base, _, fixed = server
    c = client(base)
    c.version = "1999-01-01"
    if fixed:
        with pytest.raises(McpError) as e:
            c.list_tools()
        assert e.value.code == 400
    else:
        assert c.list_tools()


def test_session_cannot_be_used_by_another_tenant(server):
    base, _, _ = server
    acme = client(base, "acme-rw")
    thief = HttpMcpClient(f"{base}/mcp", headers={"Authorization": "Bearer globex-rw"})
    thief.session_id, thief.version = acme.session_id, acme.version
    with pytest.raises(McpError) as e:
        thief.list_tools()
    assert e.value.code == 404
