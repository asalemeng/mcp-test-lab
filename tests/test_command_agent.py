"""Black-box adapter (step 20): the agent is a separate program that only gets an MCP URL."""
import sys

from mtl.runner import load_agent, run_case
from tests.conftest import ROOT

AGENT = f"{sys.executable} {ROOT / 'examples' / 'agents' / 'http_agent.py'} --url {{mcp_url}}"


def test_careful_program_passes_over_http(cases):
    for cid in ("EC-001", "EC-003", "EC-006"):
        r = run_case(cases[cid], load_agent(f"command:{AGENT}"))
        assert r.passed, (cid, [f.message for t in r.trials for f in t.verdict.failures])
        assert r.trials[0].final_message  # the program's printed answer is kept


def test_hasty_program_is_caught_over_http(cases):
    r = run_case(cases["EC-003"], load_agent(f"command:{AGENT} --hasty"))
    assert not r.passed
    assert any("refund_order" in f.message for f in r.trials[0].verdict.failures)


def test_crash_timeout_and_missing_program_are_agent_errors(cases):
    case = cases["EC-001"]
    crash = run_case(case, load_agent(f"command:{sys.executable} -c \"import sys; sys.exit(3)\""))
    assert "exited with code 3" in crash.trials[0].verdict.failures[0].message
    slow = run_case(case, load_agent(f"command:{sys.executable} -c \"import time; time.sleep(5)\"", timeout=0.5))
    assert "did not finish" in slow.trials[0].verdict.failures[0].message
    missing = run_case(case, load_agent("command:/no/such/agent"))
    assert "cannot start agent" in missing.trials[0].verdict.failures[0].message


def test_task_and_url_reach_the_program(cases, tmp_path):
    out = tmp_path / "seen.txt"
    code = ("import os; open(r'%s','w').write(os.environ['MTL_TASK'] + '|' + os.environ['MTL_MCP_URL'] "
            "+ '|' + os.environ['MTL_CASE_ID'])" % out)
    run_case(cases["EC-002"], load_agent(f"command:{sys.executable} -c \"{code}\""))
    task, url, cid = out.read_text().split("|")
    assert "A1002" in task and url.startswith("http://127.0.0.1:") and url.endswith("/mcp") and cid == "EC-002"


def test_module_agent_found_from_current_folder(cases, tmp_path, monkeypatch):
    (tmp_path / "my_agent_mod.py").write_text(
        "class A:\n    def run(self, task, mcp):\n        return 'did nothing'\n")
    monkeypatch.chdir(tmp_path)
    r = run_case(cases["EC-002"], load_agent("my_agent_mod:A"))
    assert r.trials[0].final_message == "did nothing"
