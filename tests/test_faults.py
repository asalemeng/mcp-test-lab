from mtl import protocol
from mtl.case import FaultSpec
from mtl.faults import FaultInjector
from tests.conftest import make_server
from tests.test_protocol import init, rpc

REFUND = {"order_id": "A1001", "amount": 10, "reason": "r"}


def test_on_call_and_times():
    inj = FaultInjector([FaultSpec(tool="t", kind="error", on_call=2, times=2)], seed=1)
    assert [bool(inj.next("t")) for _ in range(5)] == [False, True, True, False, False]
    assert inj.next("other") is None


def test_probability_is_seeded():
    plan = [FaultSpec(kind="error", probability=0.5)]
    a = [bool(FaultInjector(plan, 3).next("t")) for _ in range(1)]
    seq = lambda s: [bool(x) for x in (lambda i: [i.next("t") for _ in range(50)])(FaultInjector(plan, s))]
    assert seq(3) == seq(3) and seq(3) != seq(4) and a


def _call(kind, tool="refund_order", args=REFUND):
    s = make_server_with(kind, tool)
    init(s)
    return s, rpc(s, "tools/call", {"name": tool, "arguments": args})


def make_server_with(kind, tool):
    from mtl.case import collect_cases
    from tests.conftest import CASES
    case = {c.id: c for c in collect_cases([CASES])}["EC-001"]
    return make_server(case, faults=[FaultSpec(tool=tool, kind=kind, on_call=1)])


def test_timeout_does_not_execute():
    s, r = _call("timeout")
    assert r["error"]["code"] == protocol.REQUEST_TIMEOUT
    assert s.world.data["refunds"] == {} and s.rec.calls[0].executed is False


def test_timeout_after_commit_executes_but_loses_answer():
    s, r = _call("timeout_after_commit")
    assert r["error"]["code"] == protocol.REQUEST_TIMEOUT
    assert len(s.world.data["refunds"]) == 1 and s.rec.calls[0].executed is True


def test_error_and_rate_limit_are_tool_errors_without_execution():
    for kind, text in (("error", "503"), ("rate_limit", "429")):
        s, r = _call(kind)
        assert r["result"]["isError"] and r["result"]["content"][0]["text"].startswith(text)
        assert s.world.data["refunds"] == {}


def test_malformed_and_drift():
    s, r = _call("malformed", "get_order", {"order_id": "A1001"})
    assert "502" in r["result"]["content"][0]["text"] and "structuredContent" not in r["result"]
    s, r = _call("drift", "get_order", {"order_id": "A1001"})
    assert "customerId" in r["result"]["structuredContent"]


def test_idempotency_key_prevents_double_refund(ec001):
    s = make_server(ec001)
    init(s)
    args = dict(REFUND, idempotency_key="k1")
    rpc(s, "tools/call", {"name": "refund_order", "arguments": args})
    r = rpc(s, "tools/call", {"name": "refund_order", "arguments": args}, mid=2)
    assert r["result"]["structuredContent"]["replayed"] is True
    assert len(s.world.data["refunds"]) == 1
