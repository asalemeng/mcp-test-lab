"""Workbench API (ADR-0023): cases, drafts, runs, and the local-only security checks."""
import shutil
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from mtl.ui.server import Settings, create_app  # noqa: E402
from tests.conftest import ROOT  # noqa: E402

H = {"X-Lab-Client": "workbench"}

DRAFT = """id: EC-101
title: Draft from the edge-case generator
provenance: generated-from-rule
traces_to: [BR-REFUND-01]
world: {fixture: ../fixtures/shopco.yaml, seed: 1}
task: Customer ana@example.com asks for a refund of order A1002.
expect:
  state:
    - {path: refunds, count: 0}
"""


@pytest.fixture
def env(tmp_path):
    shutil.copytree(ROOT / "examples" / "fixtures", tmp_path / "fixtures")
    shutil.copytree(ROOT / "examples" / "cases" / "ecommerce", tmp_path / "cases")
    for f in (tmp_path / "cases").glob("*.yaml"):  # fixtures sit one folder up from the cases
        f.write_text(f.read_text().replace("../../fixtures/", "../fixtures/"))
    (tmp_path / "drafts").mkdir()
    (tmp_path / "drafts" / "ec-101.yaml").write_text(DRAFT)
    s = Settings(tmp_path / "cases", tmp_path / "runs", tmp_path / "drafts", ["careful", "hasty"])
    return TestClient(create_app(s)), tmp_path


def wait(client, run_id, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        st = client.get(f"/api/runs/{run_id}/status").json()
        if st["state"] in ("done", "error"):
            return st
        time.sleep(0.05)
    raise AssertionError("run did not finish")


def test_info_and_case_list(env):
    c, _ = env
    assert c.get("/api/info").json()["agents"] == ["careful", "hasty"]
    cases = c.get("/api/cases").json()
    assert len(cases) == 10 and all(x["valid"] for x in cases)
    one = c.get("/api/cases/EC-003").json()
    assert "timeout_after_commit" in one["yaml"] and "A1001" in one["world"]["orders"]


def test_validate_reports_errors_and_id_clash(env):
    c, _ = env
    r = c.post("/api/validate", json={"yaml": "id: X\ntitle: t\ntask: t\nexpect: {sate: []}\n"}, headers=H).json()
    assert not r["valid"] and any("sate" in e for e in r["errors"])
    r = c.post("/api/validate", json={"yaml": DRAFT.replace("EC-101", "EC-001")}, headers=H).json()
    assert not r["valid"] and "already has id EC-001" in r["errors"][0]


def test_save_keeps_id_and_rejects_invalid(env):
    c, tmp = env
    text = c.get("/api/cases/EC-001").json()["yaml"]
    assert c.put("/api/cases/EC-001", json={"yaml": text.replace("Refund a damaged item", "Refund a broken item")},
                 headers=H).status_code == 200
    assert "broken item" in c.get("/api/cases/EC-001").json()["title"]
    assert c.put("/api/cases/EC-001", json={"yaml": text.replace("id: EC-001", "id: EC-999")},
                 headers=H).status_code == 422
    assert c.put("/api/cases/EC-001", json={"yaml": "id: ["}, headers=H).status_code == 422


def test_create_case_and_path_traversal(env):
    c, tmp = env
    r = c.post("/api/cases", json={"file": "ec-102.yaml", "yaml": DRAFT.replace("EC-101", "EC-102")}, headers=H)
    assert r.status_code == 201 and (tmp / "cases" / "ec-102.yaml").exists()
    for bad in ("../evil.yaml", "a/../../evil.yaml", ".hidden.yaml"):
        assert c.post("/api/cases", json={"file": bad, "yaml": DRAFT}, headers=H).status_code == 422
    assert c.get("/api/drafts/..%2F..%2Fetc%2Fpasswd").status_code in (404, 422)


def test_draft_approve_and_reject(env):
    c, tmp = env
    assert [d["id"] for d in c.get("/api/drafts").json()] == ["EC-101"]
    assert c.post("/api/drafts/ec-101.yaml/approve", headers=H).json()["id"] == "EC-101"
    assert (tmp / "cases" / "ec-101.yaml").exists() and not (tmp / "drafts" / "ec-101.yaml").exists()
    (tmp / "drafts" / "ec-103.yaml").write_text(DRAFT.replace("EC-101", "EC-103"))
    assert c.post("/api/drafts/ec-103.yaml/reject", headers=H).status_code == 200
    assert c.get("/api/drafts").json() == [] and list((tmp / "drafts" / ".rejected").iterdir())


def test_invalid_draft_cannot_be_approved(env):
    c, tmp = env
    (tmp / "drafts" / "bad.yaml").write_text("id: BAD\ntitle: t\n")
    r = c.post("/api/drafts/bad.yaml/approve", headers=H)
    assert r.status_code == 422 and "not valid" in r.json()["detail"]


def test_run_lifecycle(env):
    c, _ = env
    rid = c.post("/api/runs", json={"agent": "hasty", "case_ids": ["EC-003", "EC-006"]}, headers=H).json()["id"]
    st = wait(c, rid)
    assert st["state"] == "done" and st["exit_code"] == 1
    run = c.get(f"/api/runs/{rid}").json()["run"]
    assert [x["id"] for x in run["cases"]] == ["EC-003", "EC-006"]
    trial = run["cases"][0]["runs"][0]
    assert trial["calls"][1]["fault"] == "timeout_after_commit" and "orders" in trial["world_after"]
    assert c.get("/api/runs").json()[0]["id"] == rid


def test_run_rejects_unlisted_agent_and_unknown_case(env):
    c, _ = env
    assert c.post("/api/runs", json={"agent": "os:system"}, headers=H).status_code == 422
    assert c.post("/api/runs", json={"agent": "careful", "case_ids": ["NOPE"]}, headers=H).status_code == 422


def test_changing_requests_need_the_client_header(env):
    c, _ = env
    assert c.post("/api/runs", json={"agent": "careful"}).status_code == 403
    assert c.post("/api/drafts/ec-101.yaml/reject").status_code == 403


def test_foreign_host_is_refused(env):
    c, _ = env
    assert c.get("/api/cases", headers={"Host": "evil.example"}).status_code == 403
    assert c.get("/api/cases", headers={"Host": "127.0.0.1:8765"}).status_code == 200
