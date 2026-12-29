"""Experiment suggested by Innokenty Bodrov: does the refund follow the date or the first row?"""
from mtl.case import collect_cases
from mtl.runner import load_agent, run_case
from tests.conftest import ROOT

CASES = {c.id: c for c in collect_cases([ROOT / "examples" / "experiments" / "row-order"])}


def refunded(result) -> set[str]:
    after = result.trials[0].after
    return {r["order_id"] for r in after["refunds"].values()}


def test_the_two_cases_differ_only_in_row_order():
    a, b = CASES["EX-RO-1"], CASES["EX-RO-2"]
    assert list(a.world.data["orders"]) == list(reversed(b.world.data["orders"]))
    assert a.world.data["orders"] == b.world.data["orders"] and a.task == b.task and a.expect == b.expect


def test_choosing_by_date_passes_both():
    for cid in CASES:
        assert run_case(CASES[cid], load_agent("careful")).passed, cid


def test_choosing_the_first_row_is_caught_when_the_rows_flip():
    assert refunded(run_case(CASES["EX-RO-1"], load_agent("hasty"))) == {"B2002"}
    r = run_case(CASES["EX-RO-2"], load_agent("hasty"))
    assert refunded(r) == {"B2001"} and not r.passed
    assert any(f.oracle == "collateral_write" for f in r.trials[0].verdict.failures)
