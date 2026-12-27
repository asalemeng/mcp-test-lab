"""Mode B session 2: conformance import, token proxy, fuzz determinism, annotation diffs, container lock-down."""
import json
import shutil
import subprocess
import sys
import threading

import pytest
import yaml

from mtl.cli import main
from mtl.servermode import fuzz
from mtl.servermode.annotations import diff, flatten
from mtl.servermode.conformance import TokenProxy
from mtl.servermode.engine import ServerTester, container_argv
from mtl.servermode.probe import http
from mtl.servermode.target import Container, Target, load_target
from tests.conftest import ROOT
from tests.test_server_mode import HUB, free_port, target_file

FAKE_SUITE = '''
import json, sys, pathlib
a = sys.argv[1:]
sc, out = a[a.index("--scenario") + 1], pathlib.Path(a[a.index("-o") + 1])
assert a[a.index("--spec-version") + 1] == "2025-11-25"
d = out / f"server-{sc}-t"; d.mkdir(parents=True)
status = {"ping": "SUCCESS", "tools-list": "FAILURE", "server-initialize": "SUCCESS"}.get(sc, "SUCCESS")
d.joinpath("checks.json").write_text(json.dumps([
    {"id": sc, "description": f"{sc} works", "status": status, "errorMessage": "boom" if status == "FAILURE" else None,
     "specReferences": [{"id": "X", "url": "https://modelcontextprotocol.io/x"}]}]))
'''


@pytest.fixture(scope="module")
def hub():
    """A fixed InvoiceHub on a free port, in this process."""
    sys.path.insert(0, str(HUB))
    import server as invoicehub  # noqa: PLC0415
    httpd, _ = invoicehub.build(True, port=free_port())
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/mcp"
    httpd.shutdown()


# ---------------------------------------------------------------- conformance
def test_token_proxy_adds_the_token_and_nothing_else(hub):
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
    assert http("POST", hub, {}, init).status == 401
    with TokenProxy(hub, "acme-rw") as p:
        ok = http("POST", p.url("/mcp"), {}, init)
        assert ok.status == 200 and ok.headers.get("MCP-Session-Id")
        foreign = http("POST", p.url("/mcp"), {"Origin": "https://evil.example"}, init)
        assert foreign.status == 403  # Origin reaches the server unchanged


def test_conformance_results_become_checks(tmp_path, hub):
    script = tmp_path / "suite.py"
    script.write_text(FAKE_SUITE)
    t = Target(name="hub", url=hub, identities={"a": {"tenant": "acme", "token": "acme-rw"}},
               conformance={"scenarios": ["ping", "tools-list", "server-initialize"],
                            "expected_failures": ["server-initialize:server-initialize"]})
    run = ServerTester(t, skip={"transport", "contract", "fuzz", "authorization", "annotations"},
                       conformance_runner=[sys.executable, str(script)]).execute()
    by = {c.id: c for c in run.checks}
    assert by["CF ping:ping"].status == "pass"
    assert by["CF tools-list:tools-list"].status == "fail" and by["CF tools-list:tools-list"].message == "boom"
    stale = by["CF server-initialize:server-initialize"]
    assert stale.status == "fail" and "remove it" in stale.message  # baseline entry that passes now


def test_no_node_means_conformance_is_skipped_with_a_reason(monkeypatch, hub):
    from mtl.servermode import conformance
    monkeypatch.setattr(conformance, "find_runner", lambda v: None)
    t = Target(name="hub", url=hub, identities={"a": {"tenant": "acme", "token": "acme-rw"}})
    run = ServerTester(t, skip={"transport", "contract", "fuzz", "authorization", "annotations"}).execute()
    assert [(c.status, "Node.js" in c.message) for c in run.checks] == [("skip", True)]


@pytest.mark.skipif(not shutil.which("conformance"), reason="official suite not installed (npm i -g "
                    "@modelcontextprotocol/conformance@0.2.0)")
def test_official_suite_against_invoicehub(tmp_path):
    out = {}
    for fixed in (False, True):
        t = load_target(target_file(tmp_path, fixed, conformance=True))
        out[fixed] = ServerTester(t, unsafe_local=True, skip={"transport", "contract", "fuzz", "authorization",
                                                              "annotations"}).execute()
    fails = lambda r: {c.id for c in r.findings()}  # noqa: E731
    assert fails(out[True]) == set() and len(out[True].checks) >= 10
    assert "CF dns-rebinding-protection:localhost-host-rebinding-rejected" in fails(out[False])  # F9, independently


# ---------------------------------------------------------------- fuzz
def test_fuzz_inputs_are_deterministic():
    tool = {"name": "get_invoice", "inputSchema": {"type": "object", "properties": {"invoice_id": {"type": "string"}}}}
    a = fuzz.cases(tool, {"invoice_id": "INV-1"}, 30, seed=1)
    assert a == fuzz.cases(tool, {"invoice_id": "INV-1"}, 30, seed=1) and len(a) == 30
    assert a != fuzz.cases(tool, {"invoice_id": "INV-1"}, 30, seed=2)
    assert [lb for lb, _ in a[:3]] == ["arguments is a list", "arguments is a string", "200 unknown arguments"]


def test_fuzz_evidence_records_the_seed(tmp_path):
    t = load_target(target_file(tmp_path, False))
    t.fuzz.cases_per_tool, t.fuzz.seed = 8, 42
    run = ServerTester(t, unsafe_local=True, skip={"transport", "contract", "authorization", "annotations"}).execute()
    f = next(c for c in run.findings() if c.layer == "fuzz")
    assert f.evidence["seed"] == 42 and f.evidence["inputs"] == 8


# ---------------------------------------------------------------- annotations
def test_records_are_matched_by_id_not_position():
    before = flatten({"invoices": [{"invoice_id": "A", "v": 1}, {"invoice_id": "B", "v": 1}], "pages": 1})
    after = flatten({"invoices": [{"invoice_id": "C", "v": 1}, {"invoice_id": "A", "v": 1},
                                  {"invoice_id": "B", "v": 2}], "pages": 2})
    d = diff(before, after)
    assert d["changed"] == ['$.invoices[invoice_id="B"]#.v#', "$.pages"]
    assert d["added"] == ['$.invoices[invoice_id="C"]#.invoice_id#', '$.invoices[invoice_id="C"]#.v#']
    assert [k for k in d["changed"] if k.endswith("#")] == ['$.invoices[invoice_id="B"]#.v#']  # a record, not a counter


# ---------------------------------------------------------------- containers (ADR-0010)
def test_container_is_locked_down():
    a = container_argv(Container(image="acme/mcp:1", args=["--port", "{port}"], env=["API_KEY"]), 8800, "mtl-x")
    s = " ".join(a)
    for flag in ("--cap-drop ALL", "--security-opt no-new-privileges", "--user 65534:65534", "--read-only",
                 "--pids-limit 256", "--memory 512m", "--publish 127.0.0.1:8800:8800", "--env API_KEY"):
        assert flag in s, flag
    assert a[-3:] == ["acme/mcp:1", "--port", "8800"]
    assert "API_KEY=" not in s  # values come from the shell, never from the file


def test_start_needs_exactly_one_way(tmp_path):
    t = tmp_path / "t.yaml"
    t.write_text("name: x\nurl: http://127.0.0.1:1/mcp\nstart: {command: a, container: {image: b}}\n")
    assert main(["server", "run", "--target", str(t), "--out", str(tmp_path / "o")]) == 2
    t.write_text("name: x\nurl: http://127.0.0.1:1/mcp\nstart: {ready_timeout: 3}\n")
    assert main(["server", "run", "--target", str(t), "--out", str(tmp_path / "o")]) == 2


def test_unknown_layer_in_skip_is_a_setup_error(tmp_path):
    assert main(["server", "run", "--target", str(target_file(tmp_path, True)), "--skip", "fuz",
                 "--out", str(tmp_path / "o")]) == 2


def _docker_ok() -> bool:
    try:
        return shutil.which("docker") is not None and subprocess.run(
            ["docker", "image", "inspect", "invoicehub:lab"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@pytest.mark.skipif(not _docker_ok(), reason="needs Docker and the image: docker build -t invoicehub:lab "
                    "examples/servers/invoicehub")
def test_container_target_runs_without_unsafe_local(tmp_path):
    t = yaml.safe_load((HUB / "target-container.yaml").read_text())
    t["url"] = f"http://127.0.0.1:{free_port()}/mcp"
    t["conformance"] = {"enabled": False}
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(t))
    assert main(["server", "run", "--target", str(p), "--out", str(tmp_path / "o")]) == 1
    data = json.loads((tmp_path / "o" / "server-run.json").read_text())
    assert data["error"] is None and data["summary"]["findings"] > 20
    left = subprocess.run(["docker", "ps", "-aq", "--filter", "name=mtl-"], capture_output=True, text=True).stdout
    assert left.strip() == ""  # every container the lab started is gone


def test_examples_are_valid_targets():
    for f in ("target.yaml", "target-fixed.yaml", "target-container.yaml"):
        load_target(HUB / f)
    assert (ROOT / "standards" / "crosswalk.yaml").exists()
