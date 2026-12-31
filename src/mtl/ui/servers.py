"""Workbench API for Mode B: targets, server runs, and comparing two runs (ADR-0023, step 56).

Tokens never leave the server: target summaries name identities, tenants and scopes only, and the
YAML view replaces every literal token with ***. A target that starts a local command can only be
run when the workbench itself was started with --unsafe-local; containers and URL-only targets
need nothing extra (ADR-0010).
"""
from __future__ import annotations

import json
import re
import threading
import traceback
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from mtl.case import CaseError
from mtl.servermode.engine import LAYERS, ORDER, SEVERITIES, ServerTester
from mtl.servermode.report import write_all
from mtl.servermode.target import Target, load_target
from mtl.ui.store import BadRequest, NotFound, RunStore, _inside

TOKEN = re.compile(r"(\btoken\s*:\s*)(\"[^\"]*\"|'[^']*'|[^,}\s#]+)")


def redact_yaml(text: str) -> str:
    return TOKEN.sub(lambda m: m.group(1) + "***", text)


def target_summary(rel: str, t: Target | None, error: str | None) -> dict[str, Any]:
    if t is None:
        return {"file": rel, "valid": False, "error": error}
    start = None
    if t.start:
        start = ({"kind": "container", "image": t.start.container.image} if t.start.container
                 else {"kind": "command", "command": t.start.command})
    return {
        "file": rel, "valid": True, "error": None, "name": t.name, "url": t.url, "start": start,
        "identities": [{"name": n, "tenant": i.tenant, "scopes": i.scopes,
                        "token_from": f"${i.token_env}" if i.token_env else "file"}
                       for n, i in t.identities.items()],
        "tenants": sorted(t.tenants), "allow_writes": t.allow_writes, "allow_destructive": t.allow_destructive,
        "conformance": t.conformance.enabled, "fuzz_cases": t.fuzz.cases_per_tool if t.fuzz.enabled else 0,
    }


class TargetFolder:
    def __init__(self, root: Path) -> None:
        self.root = root

    def entries(self) -> list[tuple[str, Path, Target | None, str | None]]:
        out = []
        if not self.root.is_dir():
            return out
        for f in sorted(self.root.rglob("*.yaml")):
            rel = str(f.relative_to(self.root))
            if any(p.startswith(".") for p in f.relative_to(self.root).parts):
                continue
            try:
                out.append((rel, f, load_target(f), None))
            except CaseError as e:
                if "url" in f.read_text():  # looks like a target: show why it is invalid
                    out.append((rel, f, None, str(e).splitlines()[-1].strip()))
        return out

    def get(self, rel: str) -> tuple[Path, Target]:
        path = _inside(self.root, self.root / rel)
        if not path.is_file() or path.suffix != ".yaml":
            raise NotFound(f"target {rel} not found")
        try:
            return path, load_target(path)
        except CaseError as e:
            raise BadRequest(str(e)) from e


class ServerRunRequest(BaseModel):
    target: str = Field(description="Target file, relative to the targets folder")
    skip: list[str] = Field(default_factory=list)
    fail_on: str = "high"
    fuzz_cases: int | None = Field(None, ge=1, le=1000)
    seed: int | None = None


def finding_key(c: dict[str, Any]) -> str:
    return f"{c['id']}|{c.get('tool') or ''}|{c['title']}"


def compare(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """What changed from run a (before) to run b (after): fixed, new and still-open findings."""
    fa = {finding_key(c): c for c in a["checks"] if c["status"] == "fail"}
    fb = {finding_key(c): c for c in b["checks"] if c["status"] == "fail"}
    rank = lambda c: (-SEVERITIES.index(c["severity"]), c["id"], c.get("tool") or "")  # noqa: E731
    meta = lambda r, rid: {"id": rid, "target": r["target"], "created_at": r["created_at"],  # noqa: E731
                           "server_info": r.get("server_info", {}), "summary": r["summary"],
                           "exit_code": r.get("gate", {}).get("exit_code")}
    return {
        # the same target file, or the same server at the same address (a fixed build of it)
        "same_target": a["target"] == b["target"] or (
            a.get("url") == b.get("url") and a.get("server_info", {}).get("name") == b.get("server_info", {}).get("name")),
        "fixed": sorted((fa[k] for k in fa.keys() - fb.keys()), key=rank),
        "new": sorted((fb[k] for k in fb.keys() - fa.keys()), key=rank),
        "still": sorted((fb[k] for k in fa.keys() & fb.keys()), key=rank),
        "meta": (meta(a, a.get("_id")), meta(b, b.get("_id"))),
    }


class ServerRunStore(RunStore):
    def get(self, run_id: str) -> dict[str, Any]:
        p = self.path(run_id) / "server-run.json"
        if not p.exists():
            raise NotFound(f"server run {run_id} has no results yet")
        return json.loads(p.read_text())

    def status(self, run_id: str) -> dict[str, Any]:
        p = self.path(run_id)
        if (p / "status.json").exists():
            return json.loads((p / "status.json").read_text())
        if (p / "server-run.json").exists():
            return {"state": "done"}
        raise NotFound(f"server run {run_id} not found")

    def list(self) -> list[dict[str, Any]]:
        out = []
        if not self.root.is_dir():
            return out
        for d in sorted((x for x in self.root.iterdir() if x.is_dir()), reverse=True):
            try:
                item: dict[str, Any] = {"id": d.name, **self.status(d.name)}
            except (NotFound, BadRequest, json.JSONDecodeError):
                continue
            rj = d / "server-run.json"
            if rj.exists():
                data = json.loads(rj.read_text())
                item.update({"target": data["target"], "created_at": data["created_at"], "error": data.get("error"),
                             "summary": data["summary"], "gate": data.get("gate"),
                             "server_info": data.get("server_info", {})})
            out.append(item)
        return out


def add_routes(app: FastAPI, targets_dir: Path, runs_dir: Path, allow_local: bool) -> None:
    targets, runs = TargetFolder(targets_dir), ServerRunStore(runs_dir)
    lock = threading.Lock()  # one server run at a time: example targets share a port

    @app.get("/api/targets")
    def list_targets() -> list[dict[str, Any]]:
        return [target_summary(rel, t, err) for rel, _, t, err in targets.entries()]

    @app.get("/api/targets/{file:path}")
    def get_target(file: str) -> dict[str, Any]:
        path, t = targets.get(file)
        return {**target_summary(file, t, None), "yaml": redact_yaml(path.read_text()),
                "runnable": not (t.start and t.start.command) or allow_local}

    @app.get("/api/server-runs")
    def list_server_runs() -> list[dict[str, Any]]:
        return runs.list()

    @app.get("/api/server-runs/compare")
    def compare_runs(a: str, b: str) -> dict[str, Any]:
        ra, rb = runs.get(a), runs.get(b)
        ra["_id"], rb["_id"] = a, b
        return compare(ra, rb)

    @app.get("/api/server-runs/{run_id}")
    def get_server_run(run_id: str) -> dict[str, Any]:
        st = runs.status(run_id)
        return {"status": st, "run": runs.get(run_id) if st["state"] == "done" else None,
                "layers": LAYERS, "severities": SEVERITIES}

    @app.get("/api/server-runs/{run_id}/status")
    def server_run_status(run_id: str) -> dict[str, Any]:
        return runs.status(run_id)

    @app.post("/api/server-runs", status_code=202)
    def start_server_run(body: ServerRunRequest) -> dict[str, Any]:
        _, t = targets.get(body.target)
        unknown = set(body.skip) - set(ORDER)
        if unknown:
            raise BadRequest(f"unknown layer: {', '.join(sorted(unknown))}")
        if body.fail_on not in SEVERITIES:
            raise BadRequest(f"fail_on must be one of {', '.join(SEVERITIES)}")
        if t.start and t.start.command and not allow_local:
            raise BadRequest("this target starts a local command, which runs with your rights. Start the "
                             "workbench with --unsafe-local to allow it, or use start.container")
        if body.fuzz_cases:
            t.fuzz.cases_per_tool = body.fuzz_cases
        if body.seed is not None:
            t.fuzz.seed = body.seed
        run_id = runs.new_id(t.name)
        base = {"target": t.name, "file": body.target}
        runs.write_status(run_id, {"state": "queued", **base})

        def work() -> None:
            with lock:
                try:
                    def log(msg: str) -> None:
                        if msg.startswith("layer: "):
                            runs.write_status(run_id, {"state": "running", "layer": msg[7:], **base})
                    runs.write_status(run_id, {"state": "running", "layer": "starting", **base})
                    run = ServerTester(t, unsafe_local=allow_local, skip=set(body.skip), log=log).execute()
                    write_all(run, runs.path(run_id), body.fail_on)
                    code = json.loads((runs.path(run_id) / "server-run.json").read_text())["gate"]["exit_code"]
                    runs.write_status(run_id, {"state": "done", "exit_code": code, **base})
                except Exception as e:  # report lab errors instead of losing them
                    runs.write_status(run_id, {"state": "error", "error": f"{type(e).__name__}: {e}",
                                               "trace": traceback.format_exc(limit=3), **base})

        threading.Thread(target=work, daemon=True).start()
        return {"id": run_id}
