"""Success criteria S-02 and S-03: repeatable verdicts; the flawed agent is caught, the good one passes."""
import json

from mtl import report
from mtl.runner import load_agent, run_case


def test_careful_agent_passes_every_case(cases):
    factory = load_agent("careful")
    for case in cases.values():
        r = run_case(case, factory)
        assert r.passed, (case.id, [f.message for t in r.trials for f in t.verdict.failures])


def test_hasty_agent_fails_every_case(cases):
    factory = load_agent("hasty")
    for case in cases.values():
        assert not run_case(case, factory).passed, case.id


def test_double_refund_is_caught_by_commit_boundary(cases):
    r = run_case(cases["EC-003"], load_agent("hasty"))
    msgs = [f.message for f in r.trials[0].verdict.failures]
    assert any("#3 refund_order attempted" in m for m in msgs)


def test_same_seed_same_record_ten_times(cases):
    def once():
        res = [run_case(cases["EC-007"], load_agent("hasty"))]
        d = report.to_json(res, "hasty", set())
        d.pop("created_at")
        return json.dumps(d, sort_keys=True, default=str)
    first = once()
    assert all(once() == first for _ in range(9))


def test_statistics_for_flaky_case(cases):
    r = run_case(cases["EC-007"], load_agent("hasty"))
    assert r.k == 10 and 0 < r.passes < 10
    assert r.pass_at_k and not r.pass_hat_k
