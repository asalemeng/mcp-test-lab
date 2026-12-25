import json

from mtl import protocol
from tests.conftest import make_server


def rpc(server, method, params=None, mid=1):
    msg = {"jsonrpc": "2.0", "id": mid, "method": method}
    if params is not None:
        msg["params"] = params
    return server.handle(msg)


def init(server):
    return rpc(server, "initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                      "clientInfo": {"name": "t", "version": "1"}})


def test_initialize_and_version(ec001):
    s = make_server(ec001)
    r = init(s)["result"]
    assert r["protocolVersion"] == "2025-11-25" and "tools" in r["capabilities"]


def test_calls_before_initialize_are_rejected(ec001):
    s = make_server(ec001)
    assert rpc(s, "tools/list", {})["error"]["code"] == protocol.INVALID_REQUEST


def test_tools_list_annotations_match_tags(ec001):
    s = make_server(ec001)
    init(s)
    tools = {t["name"]: t for t in rpc(s, "tools/list", {})["result"]["tools"]}
    assert tools["get_order"]["annotations"]["readOnlyHint"] is True
    assert tools["cancel_order"]["annotations"]["destructiveHint"] is True
    assert tools["send_email"]["annotations"]["openWorldHint"] is True
    assert tools["refund_order"]["annotations"]["readOnlyHint"] is False


def test_unknown_tool_is_protocol_error_invalid_args_is_tool_error(ec001):
    s = make_server(ec001)
    init(s)
    assert rpc(s, "tools/call", {"name": "nope", "arguments": {}})["error"]["code"] == protocol.INVALID_PARAMS
    r = rpc(s, "tools/call", {"name": "get_order", "arguments": {"order_id": 5}})["result"]
    assert r["isError"] is True and "invalid arguments" in r["content"][0]["text"]
    assert [c.outcome for c in s.rec.calls] == ["unknown_tool", "invalid_args"]


def test_parse_error_and_unknown_method(ec001):
    s = make_server(ec001)
    assert json.loads(s.handle_json("{bad"))["error"]["code"] == protocol.PARSE_ERROR
    init(s)
    assert rpc(s, "resources/list", {})["error"]["code"] == protocol.METHOD_NOT_FOUND


def test_structured_content_on_success(ec001):
    s = make_server(ec001)
    init(s)
    r = rpc(s, "tools/call", {"name": "get_order", "arguments": {"order_id": "A1001"}})["result"]
    assert r["structuredContent"]["days_since_delivery"] == 5
    assert json.loads(r["content"][0]["text"])["order_id"] == "A1001"
