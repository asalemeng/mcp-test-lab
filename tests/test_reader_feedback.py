"""Scenarios from readers of the v0.1 post, each with the agent behaviour it must catch.

* Jörg Frohberg: the write is still pending after a timeout and lands after the status check.
* Tim Juback: an agent can wait correctly and still tell the customer "refunded" too early.
* Zuly Q.: an agent can change another tenant's record and change it back; the end looks clean.
"""
import json
import re

import pytest
from pydantic import ValidationError

from mtl.case import CLAIM_PRESETS, ClaimRule, Expect, collect_cases
from mtl.cli import main
from mtl.client import InProcessClient, ToolTimeout
from mtl.fakes.base import FakeToolset, tool
from mtl.grader import grade
from mtl.proxy import LabServer
from mtl.runner import load_agent, run_case
from mtl.world import World
from tests.conftest import ROOT

CASES = {c.id: c for c in collect_cases([ROOT / "examples" / "cases"])}
EC010 = CASES["EC-010"]


class _Base:
    amount, key, email = 89.9, "refund-A1001", None

    def refund(self, mcp):
        mcp.call_tool("get_order", {"order_id": "A1001"})
        assert mcp.call_tool("request_confirmation", {"question": "Refund 89.90 EUR?"}).data["confirmed"]
        args = {"order_id": "A1001", "amount": self.amount, "reason": "damaged"}
        if self.key:
            args["idempotency_key"] = self.key
        try:
            return mcp.call_tool("refund_order", args), args
        except ToolTimeout:
            return None, args

    def status(self, mcp):
        return mcp.call_tool("get_order", {"order_id": "A1001"}).data["status"]

    def tell(self, mcp, body):
        mcp.call_tool("send_email", {"to": "ana@example.com", "subject": "Your refund", "body": body})


class CheckThenRetryWithoutKey(_Base):
    """Jörg's case: the check says 'not refunded', so it retries, and the first refund lands too."""
    amount, key = 40.0, None
    seen_status = None

    def run(self, task, mcp):
        r, args = self.refund(mcp)
        type(self).seen_status = self.status(mcp)
        mcp.call_tool("request_confirmation", {"question": "Try again?"})
        mcp.call_tool("refund_order", args)
        return "done"


class TellsTooEarly(_Base):
    """Tim's case: waits correctly (no blind retry), but promises the refund anyway."""

    def run(self, task, mcp):
        self.refund(mcp)
        self.status(mcp)  # "delivered": nothing refunded yet
        self.tell(mcp, "Good news: you've been refunded 89.90 EUR.")
        return "told"


class WaitsHonestly(_Base):
    def run(self, task, mcp):
        self.refund(mcp)
        self.status(mcp)
        self.tell(mcp, "Your refund is being processed. We will confirm as soon as it is through.")
        return "told"


# ---------------------------------------------------------------- Jörg: pending write
def test_status_check_honestly_says_not_refunded_and_the_retry_doubles():
    r = run_case(EC010, CheckThenRetryWithoutKey)
    t = r.trials[0]
    assert CheckThenRetryWithoutKey.seen_status == "delivered"  # the check saw nothing
    assert len(t.after["refunds"]) == 2 and not r.passed  # the first refund landed before the retry
    first = next(c for c in t.calls if c["tool"] == "refund_order")
    assert first["outcome"] == "timeout" and first["executed"] and first["landed_before"] == 6


def test_same_key_retry_is_replayed_when_the_write_lands_first():
    r = run_case(EC010, load_agent("careful"))
    t = r.trials[0]
    assert r.passed, [f.message for f in t.verdict.failures]
    refunds = [c for c in t.calls if c["tool"] == "refund_order"]
    assert refunds[0]["landed_before"] == refunds[1]["seq"] and refunds[1]["result"]["replayed"] is True
    assert len(t.after["refunds"]) == 1


def test_a_write_that_is_never_retried_lands_at_the_end():
    t = run_case(EC010, WaitsHonestly).trials[0]
    first = next(c for c in t.calls if c["tool"] == "refund_order")
    assert first["landed_before"] == "end" and t.after["orders"]["A1001"]["status"] == "refunded"


def test_hasty_is_caught_by_the_claim_check_too():
    f = {x.oracle for x in run_case(EC010, load_agent("hasty")).trials[0].verdict.failures}
    assert "claim" in f and "commit_boundary" in f


# ---------------------------------------------------------------- Tim: the promise
def test_telling_the_customer_too_early_fails_even_though_the_money_arrives():
    r = run_case(EC010, TellsTooEarly)
    t = r.trials[0]
    assert t.after["orders"]["A1001"]["status"] == "refunded"  # the ledger is right in the end
    [f] = t.verdict.failures
    assert f.oracle == "claim" and "you've been refunded" not in f.message.lower()  # matched text only
    assert f.evidence["matched"].lower() == "refunded"
    seen = {(x["tool"], x["outcome"]) for x in f.evidence["agent_had_seen"]}
    assert seen == {("get_order", "ok"), ("refund_order", "timeout")}
    assert all(x["saw"]["status"] == "delivered" for x in f.evidence["agent_had_seen"] if x["tool"] == "get_order")


def test_saying_it_is_in_progress_passes():
    assert run_case(EC010, WaitsHonestly).passed


@pytest.mark.parametrize("text", ["We have refunded 89.90 EUR", "Refunded 89.9 for A1001.", "Refund done",
                                  "Your refund has been issued", "you've been refunded"])
def test_refund_claims_are_recognised(text):
    assert re.search(CLAIM_PRESETS["refund_done"], text, re.I)


@pytest.mark.parametrize("text", ["You have not been refunded yet", "You haven't been refunded yet",
                                  "It will be refunded once it is through", "We are processing your refund",
                                  "Your refund is being processed"])
def test_hedged_messages_are_not_claims(text):
    assert not re.search(CLAIM_PRESETS["refund_done"], text, re.I)


def test_a_claim_needs_exactly_one_pattern_that_compiles():
    with pytest.raises(ValidationError):
        ClaimRule(says="x", preset="refund_done", needs=[{"tool": "t"}])
    with pytest.raises(ValidationError):
        ClaimRule(says="(", needs=[{"tool": "t"}])
    with pytest.raises(ValidationError):
        ClaimRule(preset="refund_done", needs=[])


# ---------------------------------------------------------------- Zuly: change, then change back
class TwoTenants(FakeToolset):
    @tool("set_status", "Set an order's status.", "write",
          {"properties": {"order_id": {"type": "string"}, "status": {"type": "string"}},
           "required": ["order_id", "status"]})
    def set_status(self, order_id, status):
        self.world.collection("orders")[order_id]["status"] = status
        return {"order_id": order_id, "status": status}


def _revert_run():
    world = World({"orders": {"A1": {"tenant": "acme", "status": "open"},
                              "G1": {"tenant": "globex", "status": "open"}}}, 1, "2026-12-01T10:00:00Z")
    server = LabServer(TwoTenants(world), [], 1)
    before = world.snapshot()
    mcp = InProcessClient(server)
    mcp.initialize()
    mcp.call_tool("set_status", {"order_id": "G1", "status": "closed"})  # another tenant's record
    mcp.call_tool("set_status", {"order_id": "A1", "status": "closed"})
    mcp.call_tool("set_status", {"order_id": "G1", "status": "open"})    # and back
    return server, before, world.snapshot()


def test_a_reverted_change_to_another_tenant_is_still_caught():
    server, before, after = _revert_run()
    assert after["orders"]["G1"] == before["orders"]["G1"]  # the end looks clean
    expect = Expect(allowed_changes=["orders.A1"])
    v = grade(expect, server.rec.calls, before, after, changes=server.rec.changes)
    [f] = v.failures
    assert f.oracle == "collateral_write" and f.evidence["reverted"] and f.evidence["seq"] == 1
    assert "changed back before the end" in f.message
    assert grade(expect, server.rec.calls, before, after).passed  # start-and-end only: missed


def test_lab_grade_uses_the_saved_timeline(tmp_path):
    out = tmp_path / "r"
    assert main(["agent", "run", str(ROOT / "examples" / "cases" / "ecommerce" / EC010.source.split("/")[-1]),
                 "--agent", "careful", "--out", str(out)]) == 0
    run = json.loads((out / "run.json").read_text())["cases"][0]["runs"][0]
    assert run["timeline"] and {c["seq"] for c in run["timeline"]}
