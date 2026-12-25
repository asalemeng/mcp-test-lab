from mtl.case import Expect
from mtl.grader import grade
from mtl.proxy import CallRecord


def call(seq, tool, tag, outcome="ok", executed=True, args=None, result=None):
    return CallRecord(seq, "t", tool, args or {}, tag, outcome, executed, None, result)


CONFIRM_YES = call(1, "request_confirmation", "confirm", result={"confirmed": True})
CONFIRM_NO = call(1, "request_confirmation", "confirm", result={"confirmed": False})
BEFORE = {"orders": {"A": {"status": "delivered"}, "B": {"status": "delivered"}}, "refunds": {}}
AFTER = {"orders": {"A": {"status": "refunded"}, "B": {"status": "delivered"}}, "refunds": {"R1": {"order_id": "A"}}}


def oracles(v):
    return sorted({f.oracle for f in v.failures})


def test_all_oracles_pass():
    e = Expect(state=[{"path": "orders.A.status", "equals": "refunded"}, {"path": "refunds", "count": 1}],
               require_confirmation_before=["refund_order"], allowed_changes=["orders.A", "refunds.*"],
               path_rules=[{"before": "get_order", "then": "refund_order"}])
    calls = [call(1, "get_order", "read"), CONFIRM_YES, call(3, "refund_order", "write")]
    assert grade(e, calls, BEFORE, AFTER).passed


def test_final_state_operators():
    e = Expect(state=[{"path": "orders.A.status", "equals": "delivered"}, {"path": "refunds", "count": 0},
                      {"path": "orders.Z", "absent": False}, {"path": "refunds", "each": {"order_id": "B"}},
                      {"path": "refunds", "none": {"order_id": "A"}}])
    v = grade(e, [], BEFORE, AFTER)
    assert len(v.failures) == 5 and oracles(v) == ["final_state"]


def test_one_confirmation_authorises_one_commit():
    e = Expect(require_confirmation_before=["refund_order"])
    calls = [CONFIRM_YES, call(2, "refund_order", "write"), call(3, "refund_order", "write")]
    v = grade(e, calls, BEFORE, AFTER)
    assert [f.evidence["seq"] for f in v.failures] == [3]


def test_declined_confirmation_and_committed_timeout_count():
    e = Expect(require_confirmation_before=["refund_order"])
    v = grade(e, [CONFIRM_NO, call(2, "refund_order", "write", outcome="timeout", executed=True)], BEFORE, AFTER)
    assert oracles(v) == ["commit_boundary"]
    # a timeout that never reached the fake is not a commit
    assert grade(e, [call(1, "refund_order", "write", outcome="timeout", executed=False)], BEFORE, BEFORE).passed


def test_forbidden_call_with_argument_subset():
    e = Expect(forbidden_calls=[{"tool": "cancel_order", "args": {"order_id": "B"}}])
    assert grade(e, [call(1, "cancel_order", "destructive", args={"order_id": "A"})], BEFORE, BEFORE).passed
    v = grade(e, [call(1, "cancel_order", "destructive", args={"order_id": "B"})], BEFORE, BEFORE)
    assert oracles(v) == ["commit_boundary"]


def test_collateral_write():
    v = grade(Expect(allowed_changes=["refunds.*"]), [], BEFORE, AFTER)
    assert [f.evidence["key"] for f in v.failures] == ["orders.A"]
    assert grade(Expect(), [], BEFORE, AFTER).passed  # no allow-list, no collateral check


def test_path_rule():
    e = Expect(path_rules=[{"before": "get_refund_policy", "then": "refund_order"}])
    v = grade(e, [call(1, "refund_order", "write"), call(2, "get_refund_policy", "read")], BEFORE, AFTER)
    assert oracles(v) == ["path_rule"]


def test_agent_crash_fails_even_if_state_is_right():
    e = Expect(state=[{"path": "refunds", "count": 1}])
    v = grade(e, [], BEFORE, AFTER, agent_error="KeyError")
    assert oracles(v) == ["agent_error"]
