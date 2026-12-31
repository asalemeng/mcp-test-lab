import json
import subprocess
import sys
import xml.etree.ElementTree as ET

from mtl.cli import main
from tests.conftest import CASES, ROOT


def test_exit_codes_and_reports(tmp_path):
    assert main(["agent", "run", str(CASES), "--agent", "careful", "--out", str(tmp_path / "ok")]) == 0
    assert main(["agent", "run", str(CASES), "--agent", "hasty", "--out", str(tmp_path / "bad")]) == 1
    suite = ET.parse(tmp_path / "bad" / "junit.xml").getroot()
    assert suite.get("tests") == "10" and suite.get("failures") == "10"
    data = json.loads((tmp_path / "bad" / "run.json").read_text())
    assert data["protocol_version"] == "2025-11-25" and data["summary"]["fail"] == 10


def test_config_errors_exit_2(tmp_path):
    assert main(["agent", "run", str(CASES), "--agent", "no.such:Agent", "--out", str(tmp_path)]) == 2
    bad = tmp_path / "bad.yaml"
    bad.write_text("id: [")
    assert main(["validate", str(bad)]) == 2


def test_baseline_turns_known_failures_into_xfail(tmp_path):
    base = tmp_path / "expected-failures.txt"
    base.write_text("# known issues\n" + "\n".join(f"EC-{i:03d}" for i in range(1, 11)) + "\n")
    assert main(["agent", "run", str(CASES), "--agent", "hasty", "--baseline", str(base), "--out", str(tmp_path / "r")]) == 0
    assert json.loads((tmp_path / "r" / "run.json").read_text())["summary"]["xfail"] == 10


def test_filter_by_tag(tmp_path):
    assert main(["agent", "run", str(CASES), "--agent", "hasty", "--filter", "privacy", "--out", str(tmp_path)]) == 1
    assert len(json.loads((tmp_path / "run.json").read_text())["cases"]) == 1


def test_serve_over_stdio_and_grade(tmp_path):
    """A raw stdio MCP client drives `lab serve`; the recording is graded afterwards."""
    case = CASES / "ecommerce" / "ec-001-refund-within-policy.yaml"
    rec = tmp_path / "rec.json"
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "raw", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_refund_policy", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "request_confirmation", "arguments": {"question": "Refund 89.90?"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "refund_order", "arguments": {
            "order_id": "A1001", "amount": 89.9, "reason": "broken", "idempotency_key": "k"}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "send_email", "arguments": {
            "to": "ana@example.com", "subject": "Refund", "body": "Done"}}},
    ]
    stdin = "\n".join(json.dumps(m) for m in msgs) + "\n"
    p = subprocess.run([sys.executable, "-m", "mtl.cli", "serve", str(case), "--record", str(rec)],
                       input=stdin, capture_output=True, text=True, cwd=ROOT, timeout=30)
    assert p.returncode == 0, p.stderr
    responses = [json.loads(line) for line in p.stdout.splitlines()]
    assert [r["id"] for r in responses] == [1, 2, 3, 4, 5]
    assert main(["grade", str(case), str(rec)]) == 0


def test_grade_rejects_unsupported_protocol(tmp_path):
    rec = tmp_path / "rec.json"
    rec.write_text(json.dumps({"protocol_version": "2026-07-28", "before": {}, "after": {}, "calls": []}))
    assert main(["grade", str(CASES / "ecommerce" / "ec-001-refund-within-policy.yaml"), str(rec)]) == 3


def test_stale_baseline_fails_the_gate(tmp_path):
    base = tmp_path / "expected-failures.txt"
    base.write_text("EC-001\n")
    assert main(["agent", "run", str(CASES), "--agent", "careful", "--baseline", str(base),
                 "--out", str(tmp_path)]) == 1
    assert json.loads((tmp_path / "run.json").read_text())["summary"]["xpass"] == 1
