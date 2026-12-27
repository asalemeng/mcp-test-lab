"""Streamable HTTP (MCP 2025-11-25): the transport rules, a graded session, and the official SDK."""
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

from mtl.case import load_case
from mtl.grader import grade
from mtl.http_transport import HttpLab, HttpServerThread
from mtl.stdio import CaseSession
from tests.conftest import CASES, ROOT

CASE = CASES / "ecommerce" / "ec-001-refund-within-policy.yaml"
ACCEPT = "application/json, text/event-stream"
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}


def post(url, msg, headers=None, raw=None):
    data = raw if raw is not None else json.dumps(msg).encode()
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "Accept": ACCEPT, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def other(url, method, headers=None):
    req = urllib.request.Request(url, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


@pytest.fixture
def lab():
    s = CaseSession.start(load_case(CASE))
    with HttpServerThread(HttpLab(s.server)) as srv:
        yield srv.url, s


def session(url):
    st, h, body = post(url, INIT)
    assert st == 200
    sid = h.get("MCP-Session-Id") or h.get("Mcp-Session-Id")
    assert sid and all(0x21 <= ord(c) <= 0x7E for c in sid)
    assert json.loads(body)["result"]["protocolVersion"] == "2025-11-25"
    return {"MCP-Session-Id": sid, "MCP-Protocol-Version": "2025-11-25"}


def test_initialize_assigns_session_and_notification_gets_202(lab):
    url, _ = lab
    h = session(url)
    st, _, body = post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, h)
    assert st == 202 and body == b""


def test_session_rules(lab):
    url, _ = lab
    h = session(url)
    tools = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    assert post(url, tools)[0] == 400                                       # no session id
    assert post(url, tools, {"MCP-Session-Id": "nope"})[0] == 404             # unknown session
    assert post(url, tools, {**h, "MCP-Protocol-Version": "1999-01-01"})[0] == 400  # unsupported version
    st, _, body = post(url, tools, h)
    assert st == 200 and {t["name"] for t in json.loads(body)["result"]["tools"]} >= {"get_order", "refund_order"}
    assert other(url, "DELETE", h) == 204
    assert post(url, tools, h)[0] == 404                                      # ended session


def test_origin_accept_batch_get_and_path(lab):
    url, _ = lab
    assert post(url, INIT, {"Origin": "https://evil.example"})[0] == 403
    assert post(url, INIT, {"Origin": "http://localhost:3000"})[0] == 200
    assert post(url, INIT, {"Accept": "application/json"})[0] == 406
    assert post(url, None, raw=b"[" + json.dumps(INIT).encode() + b"]")[0] == 400
    assert post(url, None, raw=b"{not json")[0] == 400
    assert other(url, "GET", {"Accept": "text/event-stream"}) == 405
    assert post(url.replace("/mcp", "/other"), INIT)[0] == 404


def test_sse_mode():
    s = CaseSession.start(load_case(CASE))
    with HttpServerThread(HttpLab(s.server, sse=True)) as srv:
        st, h, body = post(srv.url, INIT)
        assert st == 200 and h["Content-Type"].startswith("text/event-stream")
        data = [ln[6:] for ln in body.decode().splitlines() if ln.startswith("data: ")]
        assert json.loads(data[0])["result"]["protocolVersion"] == "2025-11-25"


def test_full_session_is_graded(lab):
    url, s = lab
    h = session(url)
    calls = [("get_refund_policy", {}), ("request_confirmation", {"question": "Refund 89.90?"}),
             ("refund_order", {"order_id": "A1001", "amount": 89.9, "reason": "broken", "idempotency_key": "k"}),
             ("send_email", {"to": "ana@example.com", "subject": "Refund", "body": "Done"})]
    for i, (name, args) in enumerate(calls, start=10):
        st, _, body = post(url, {"jsonrpc": "2.0", "id": i, "method": "tools/call",
                                 "params": {"name": name, "arguments": args}}, h)
        assert st == 200 and not json.loads(body)["result"]["isError"]
    case = load_case(CASE)
    v = grade(case.expect, s.server.rec.calls, s.before, s.world.snapshot())
    assert v.passed, [f.message for f in v.failures]


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_cli_serve_http_and_grade(tmp_path):
    port, rec = _free_port(), tmp_path / "rec.json"
    p = subprocess.Popen([sys.executable, "-m", "mtl.cli", "serve", str(CASE), "--http", "--port", str(port),
                          "--record", str(rec)], cwd=ROOT, stdout=subprocess.PIPE, text=True)
    try:
        assert "MCP endpoint" in p.stdout.readline()
        url = f"http://127.0.0.1:{port}/mcp"
        h = session(url)
        post(url, {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                   "params": {"name": "get_order", "arguments": {"order_id": "A1001"}}}, h)
        for _ in range(100):
            if rec.exists() and json.loads(rec.read_text())["calls"]:
                break
            time.sleep(0.05)
    finally:
        p.terminate()
        p.wait(timeout=10)
    data = json.loads(rec.read_text())
    assert data["calls"][0]["tool"] == "get_order" and data["protocol_version"] == "2025-11-25"
    from mtl.cli import main
    assert main(["grade", str(CASE), str(rec)]) == 1  # looked, refunded nothing: correctly a fail


@pytest.mark.parametrize("sse", [False, True])
def test_official_sdk_over_http(sse):
    pytest.importorskip("mcp")
    anyio = pytest.importorskip("anyio")
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    s = CaseSession.start(load_case(CASE))
    with HttpServerThread(HttpLab(s.server, sse=sse)) as srv:
        async def go():
            async with streamable_http_client(srv.url) as streams:
                read, write = streams[0], streams[1]
                async with ClientSession(read, write) as cs:
                    await cs.initialize()
                    names = {t.name for t in (await cs.list_tools()).tools}
                    res = await cs.call_tool("get_order", {"order_id": "A1001"})
                    return names, res
        names, res = anyio.run(go)
    assert {"get_order", "refund_order"} <= names
    assert not getattr(res, "is_error", getattr(res, "isError", None))
    assert s.server.rec.protocol_version == "2025-11-25" and s.server.rec.calls[0].tool == "get_order"
