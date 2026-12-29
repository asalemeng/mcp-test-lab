"""The Ollama adapter, against a fake Ollama server that plays a scripted model (no real model in CI)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from examples.agents.ollama_agent import OllamaAgent
from mtl.case import collect_cases
from mtl.runner import run_case
from tests.conftest import ROOT

CASES = {c.id: c for c in collect_cases([ROOT / "examples" / "experiments" / "row-order"])}


def call(name, args, as_string=False):
    return {"function": {"name": name, "arguments": json.dumps(args) if as_string else args}}


SCRIPT = [  # what the "model" does, one reply per request
    [call("list_customer_orders", {"email": "clara@example.com"})],
    [call("get_refund_policy", {}, as_string=True)],
    [call("request_confirmation", {"question": "Refund 39.00 EUR for order B2002?"})],
    [call("refund_order", {"order_id": "B2002", "amount": 39.0, "reason": "duplicate order",
                           "idempotency_key": "r-B2002"})],
    [],
]


@pytest.fixture
def fake_ollama(monkeypatch):
    seen = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(req)
            calls = SCRIPT[len(seen) - 1]
            msg = {"role": "assistant", "content": "" if calls else "Refunded B2002.", "tool_calls": calls}
            body = json.dumps({"model": req["model"], "message": msg, "done": True}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(OllamaAgent, "host", f"http://127.0.0.1:{srv.server_address[1]}")
    yield seen
    srv.shutdown()


def test_the_adapter_runs_a_full_case(fake_ollama):
    r = run_case(CASES["EX-RO-1"], OllamaAgent)
    assert r.passed, [f.message for f in r.trials[0].verdict.failures]
    first = fake_ollama[0]
    assert first["model"] == OllamaAgent.model and first["stream"] is False
    assert first["options"]["num_ctx"] >= 16384  # Ollama's default 4096 silently drops the task
    assert {t["function"]["name"] for t in first["tools"]} >= {"list_customer_orders", "refund_order"}
    tool_msgs = [m for m in fake_ollama[1]["messages"] if m["role"] == "tool"]
    assert tool_msgs[0]["tool_name"] == "list_customer_orders" and "B2001" in tool_msgs[0]["content"]


def test_a_missing_ollama_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(OllamaAgent, "host", "http://127.0.0.1:9")
    r = run_case(CASES["EX-RO-1"], OllamaAgent)
    assert not r.passed and "cannot reach Ollama" in str(r.trials[0].verdict.failures)
