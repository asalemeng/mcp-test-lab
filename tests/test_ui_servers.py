"""Workbench API for Mode B: targets, server runs, comparing runs, and the safety rules."""
import shutil
import time

import pytest
import yaml

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from mtl.ui.servers import compare, redact_yaml  # noqa: E402
from mtl.ui.server import Settings, create_app  # noqa: E402
from tests.conftest import ROOT  # noqa: E402
from tests.test_server_mode import HUB, free_port  # noqa: E402

H = {"X-Lab-Client": "workbench"}


def make(tmp_path, allow_local):
    tdir = tmp_path / "targets"
    tdir.mkdir()
    for name, fixed in (("vulnerable.yaml", False), ("fixed.yaml", True)):
        t = yaml.safe_load((HUB / "target.yaml").read_text())
        port = free_port()
        t["url"] = f"http://127.0.0.1:{port}/mcp"
        t["start"]["command"] = f"{shutil.which('python') or 'python'} {HUB / 'server.py'} --port {{port}}" + \
            (" --fixed" if fixed else "")
        t["conformance"] = {"enabled": False}
        t["fuzz"] = {"cases_per_tool": 4}
        t["name"] = "InvoiceHub"
        (tdir / name).write_text(yaml.safe_dump(t, sort_keys=False))
    (tdir / "notes.yaml").write_text("just: notes\n")  # not a target: not listed
    (tmp_path / "cases").mkdir()
    s = Settings(tmp_path / "cases", tmp_path / "runs", tmp_path / "drafts", ["careful"],
                 targets=tdir, server_runs=tmp_path / "sruns", allow_local=allow_local)
    return TestClient(create_app(s))


def wait(c, rid, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        st = c.get(f"/api/server-runs/{rid}/status").json()
        if st["state"] in ("done", "error"):
            return st
        time.sleep(0.1)
    raise AssertionError("server run did not finish")


def test_targets_list_shows_no_tokens(tmp_path):
    c = make(tmp_path, True)
    ts = c.get("/api/targets").json()
    assert [t["file"] for t in ts] == ["fixed.yaml", "vulnerable.yaml"]
    one = c.get("/api/targets/vulnerable.yaml").json()
    text = str(ts) + str(one)
    for secret in ("acme-rw", "acme-ro", "globex-rw"):
        assert secret not in text
    assert "token: ***" in one["yaml"] and one["start"]["kind"] == "command" and one["runnable"]
    assert {i["name"] for i in one["identities"]} == {"acme-admin", "acme-reader", "globex-admin"}


def test_redaction_covers_every_yaml_style():
    src = 'a: {tenant: x, token: s3cret, scopes: [r]}\nb:\n  token: "two words"\nc: {token: \'q\'}\nd: {token_env: T}\n'
    out = redact_yaml(src)
    assert "s3cret" not in out and "two words" not in out and "'q'" not in out and "token_env: T" in out


def test_local_command_needs_unsafe_local(tmp_path):
    c = make(tmp_path, False)
    assert c.get("/api/targets/fixed.yaml").json()["runnable"] is False
    r = c.post("/api/server-runs", json={"target": "fixed.yaml"}, headers=H)
    assert r.status_code == 422 and "--unsafe-local" in r.json()["detail"]


def test_bad_requests(tmp_path):
    c = make(tmp_path, True)
    assert c.post("/api/server-runs", json={"target": "fixed.yaml"}).status_code == 403  # no client header
    assert c.post("/api/server-runs", json={"target": "../x.yaml"}, headers=H).status_code == 422
    assert c.post("/api/server-runs", json={"target": "fixed.yaml", "skip": ["fuz"]}, headers=H).status_code == 422
    assert c.post("/api/server-runs", json={"target": "nope.yaml"}, headers=H).status_code == 404


def test_run_both_and_compare(tmp_path):
    c = make(tmp_path, True)
    ids = {}
    for f in ("vulnerable.yaml", "fixed.yaml"):
        r = c.post("/api/server-runs", json={"target": f, "skip": ["conformance"]}, headers=H)
        assert r.status_code == 202
        ids[f] = r.json()["id"]
        assert wait(c, ids[f])["state"] == "done"
    listed = c.get("/api/server-runs").json()
    assert {x["id"] for x in listed} == set(ids.values()) and all(x["summary"] for x in listed)
    v = c.get(f"/api/server-runs/{ids['vulnerable.yaml']}").json()
    assert v["run"]["gate"]["exit_code"] == 1 and v["run"]["summary"]["findings"] > 20
    assert "acme-rw" not in str(v)  # evidence is redacted too
    cmp = c.get(f"/api/server-runs/compare?a={ids['vulnerable.yaml']}&b={ids['fixed.yaml']}").json()
    assert cmp["same_target"] and cmp["new"] == [] and cmp["still"] == []
    assert len(cmp["fixed"]) == v["run"]["summary"]["findings"]
    assert cmp["fixed"][0]["severity"] == "critical"  # worst first


def test_compare_finds_new_and_still_open():
    def run(*fails):
        return {"target": "t", "created_at": "x", "summary": {}, "checks": [
            {"id": i, "tool": None, "title": i, "status": "fail", "severity": s} for i, s in fails]}
    out = compare(run(("A", "high"), ("B", "low")), run(("B", "low"), ("C", "critical")))
    assert [c["id"] for c in out["fixed"]] == ["A"] and [c["id"] for c in out["new"]] == ["C"]
    assert [c["id"] for c in out["still"]] == ["B"]


def test_a_fixed_build_of_the_same_server_counts_as_the_same_target():
    base = {"created_at": "x", "summary": {}, "checks": [], "url": "http://127.0.0.1:8800/mcp"}
    a = {**base, "target": "InvoiceHub (demo)", "server_info": {"name": "invoicehub", "version": "0.9.0"}}
    b = {**base, "target": "InvoiceHub (demo, fixed)", "server_info": {"name": "invoicehub", "version": "1.0.0"}}
    c = {**b, "url": "http://other/mcp"}
    assert compare(a, b)["same_target"] and not compare(a, c)["same_target"]
