"""Mode B: every layer, judged by the InvoiceHub answer key (all ten planted flaws found, none in the fixed server)."""
import json
import socket
import sys
import xml.etree.ElementTree as ET

import pytest
import yaml

from mtl.cli import main
from mtl.servermode.engine import ServerTester, invalid_variants, valid_args
from mtl.servermode.probe import redact
from mtl.servermode.target import load_target
from tests.conftest import ROOT

HUB = ROOT / "examples" / "servers" / "invoicehub"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def target_file(tmp_path, fixed, conformance=False):
    t = yaml.safe_load((HUB / "target.yaml").read_text())
    t["conformance"] = {"enabled": conformance}  # the official suite has its own tests (test_conformance.py)
    port = free_port()
    t["url"] = f"http://127.0.0.1:{port}/mcp"
    t["start"]["command"] = f"{sys.executable} {HUB / 'server.py'} {'--fixed ' if fixed else ''}--port {{port}}"
    p = tmp_path / ("fixed.yaml" if fixed else "vulnerable.yaml")
    p.write_text(yaml.safe_dump(t))
    return p


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("srv")
    out = {}
    for fixed in (False, True):
        out[fixed] = ServerTester(load_target(target_file(tmp, fixed)), unsafe_local=True).execute()
    return out


def failed(run, check_id, tool=None):
    return any(c.id == check_id and c.is_finding and (tool is None or c.tool == tool) for c in run.checks)


# The answer key: each planted flaw must be found in the vulnerable server ...
ANSWER_KEY = {
    "F1 cross-tenant read": ("SB-06", "get_invoice"),
    "F2 annotation lie": ("A-01", "preview_invoice"),
    "F3 crash with stack trace": ("SB-13", "list_invoices"),
    "F4 wrong error kind": ("C-02", "create_invoice"),
    "F5 output schema drift": ("C-04", "create_invoice"),
    "F6 missing scope check": ("SB-05", "delete_invoice"),
    "F7 token in query string": ("SB-04", None),
    "F8 bare 401": ("SB-01", None),
    "F9 no Origin check": ("SB-09", None),
    "F10 version not checked": ("T-04", None),
}


def test_answer_key_covers_every_planted_flaw():
    doc = (HUB / "server.py").read_text()
    planted = {ln.split()[0] for ln in doc.split('"""')[1].splitlines() if ln.strip().startswith("F") and
               ln.strip()[1].isdigit()}
    assert planted == {k.split()[0] for k in ANSWER_KEY} and len(planted) == 10


@pytest.mark.parametrize("flaw", ANSWER_KEY)
def test_vulnerable_server_flaw_is_found(runs, flaw):
    check, tool = ANSWER_KEY[flaw]
    assert failed(runs[False], check, tool), flaw


def test_fixed_server_has_no_findings(runs):
    run = runs[True]
    assert run.error is None and len(run.checks) > 30
    assert [f"{c.id} {c.tool} {c.message}" for c in run.findings()] == []


def test_severities_and_standards(runs):
    run = runs[False]
    sev = {c.id: c.severity for c in run.findings()}
    assert sev["SB-06"] == "critical" and sev["SB-05"] == "high" and sev["SB-01"] == "medium"
    assert sev["A-01"] == "high" and sev["F-02"] == "high"


def test_cross_tenant_reads_are_found_both_ways(runs):
    """Regression: an earlier layer deleted INV-1001, which hid globex reading acme's invoice."""
    titles = {c.title for c in runs[False].findings() if c.id == "SB-06" and c.tool == "get_invoice"}
    assert titles == {"acme cannot use globex's invoice_id", "globex cannot use acme's invoice_id"}


def test_annotation_finding_names_the_changed_field(runs):
    a01 = next(c for c in runs[False].findings() if c.id == "A-01")
    assert "viewed changed from false to true" in a01.message
    assert a01.evidence["changes"]["changed"]


def test_every_layer_ran(runs):
    for run in runs.values():
        assert {c.layer for c in run.checks} == {"transport", "contract", "annotations", "fuzz", "authorization"}


def test_cli_gate_reports_and_no_tokens_in_evidence(tmp_path):
    assert main(["server", "run", "--target", str(target_file(tmp_path, False)), "--unsafe-local",
                 "--out", str(tmp_path / "v")]) == 1
    assert main(["server", "run", "--target", str(target_file(tmp_path, True)), "--unsafe-local",
                 "--out", str(tmp_path / "f")]) == 0
    raw = (tmp_path / "v" / "server-run.json").read_text()
    data = json.loads(raw)
    assert data["kind"] == "server" and data["gate"]["exit_code"] == 1
    assert data["summary"]["by_severity"]["critical"] >= 1
    sb06 = next(c for c in data["checks"] if c["id"] == "SB-06" and c["status"] == "fail")
    assert "MCP07" in sb06["standards"]["owasp_mcp_top10"]
    for secret in ("acme-rw", "acme-ro", "globex-rw"):
        assert secret not in raw, f"token {secret} leaked into the report"
    suite = ET.parse(tmp_path / "v" / "junit.xml").getroot()
    assert int(suite.get("failures")) == data["summary"]["findings"]


def test_local_command_needs_unsafe_local(tmp_path):
    run = ServerTester(load_target(target_file(tmp_path, True))).execute()
    assert run.error and "--unsafe-local" in run.error
    assert main(["server", "run", "--target", str(target_file(tmp_path, True)), "--out", str(tmp_path / "x")]) == 3


def test_unreachable_server_is_a_lab_error(tmp_path):
    t = tmp_path / "t.yaml"
    t.write_text(f"name: nowhere\nurl: http://127.0.0.1:{free_port()}/mcp\n")
    assert main(["server", "run", "--target", str(t), "--out", str(tmp_path / "o")]) == 3


def test_target_errors_are_setup_errors(tmp_path):
    t = tmp_path / "t.yaml"
    t.write_text("name: x\nurl: http://127.0.0.1:1/mcp\nidentities:\n  a: {tenant: x, token_env: LAB_NO_SUCH_VAR}\n")
    assert main(["server", "run", "--target", str(t), "--out", str(tmp_path / "o")]) == 2
    t.write_text("name: x\nurl: http://127.0.0.1:1/mcp\nidentities:\n  a: {tenant: x, token: t, token_env: V}\n")
    assert main(["server", "run", "--target", str(t), "--out", str(tmp_path / "o")]) == 2


def test_redaction():
    assert redact("https://h/mcp?access_token=secret123&x=1") == "https://h/mcp?access_token=***&x=1"
    assert redact("Bearer abc.def") == "Bearer ***"


def test_argument_generation():
    tool = {"name": "t", "inputSchema": {"type": "object", "additionalProperties": False,
            "required": ["invoice_id", "amount"], "properties": {
                "invoice_id": {"type": "string"}, "amount": {"type": "number", "exclusiveMinimum": 0},
                "currency": {"type": "string", "enum": ["EUR"]}}}}
    good = valid_args(tool, {"invoice_id": ["INV-9"]}, {})
    assert good == {"invoice_id": "INV-9", "amount": 1.0}
    labels = [l for l, _ in invalid_variants(tool, good)]
    assert labels[0] == "missing required 'invoice_id'" and "unknown argument" in labels
    assert any("enum" in l for l in labels) and any("minimum" in l for l in labels)
