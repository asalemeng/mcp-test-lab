"""FastAPI app for the local workbench (ADR-0023)."""
from __future__ import annotations

import threading
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from mtl import __version__, protocol, report
from mtl.runner import BUILTIN_AGENTS, load_agent, run_case
from mtl.ui.store import (BadRequest, CaseFolder, Conflict, NotFound, RunStore, move_draft,
                          reject_draft, safe_name, validate_text)

STATIC = Path(__file__).parent / "static"
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "testserver"}
CLIENT_HEADER = ("x-lab-client", "workbench")


@dataclass
class Settings:
    cases: Path
    runs: Path
    drafts: Path
    agents: list[str] = field(default_factory=lambda: list(BUILTIN_AGENTS))
    targets: Path | None = None          # Mode B: folder of target.yaml files
    server_runs: Path | None = None      # Mode B: folder for stored server runs
    allow_local: bool = False            # --unsafe-local: targets may start a local command


class CaseText(BaseModel):
    yaml: str = Field(max_length=200_000)


class NewCase(CaseText):
    file: str = Field(description="File name, e.g. ec-010-new.yaml, optionally in a subfolder: ecommerce/ec-010.yaml")


class ValidateRequest(CaseText):
    file: str | None = None


class RunRequest(BaseModel):
    agent: str
    case_ids: list[str] = Field(default_factory=list, description="Empty means all valid cases")
    trials: int | None = Field(None, ge=1, le=100)


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="MCP test lab workbench", version=__version__, docs_url="/api/docs", redoc_url=None)
    cases, drafts, runs = CaseFolder(settings.cases), CaseFolder(settings.drafts), RunStore(settings.runs)
    lock = threading.Lock()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
        if host not in ALLOWED_HOSTS:
            return JSONResponse({"detail": "host not allowed"}, status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS") and \
                request.headers.get(CLIENT_HEADER[0]) != CLIENT_HEADER[1]:
            return JSONResponse({"detail": "missing X-Lab-Client header"}, status_code=403)
        return await call_next(request)

    @app.exception_handler(NotFound)
    async def _nf(_, e):  # noqa: ANN001
        return JSONResponse({"detail": str(e)}, status_code=404)

    @app.exception_handler(BadRequest)
    async def _br(_, e):  # noqa: ANN001
        return JSONResponse({"detail": str(e)}, status_code=422)

    @app.exception_handler(Conflict)
    async def _cf(_, e):  # noqa: ANN001
        return JSONResponse({"detail": str(e)}, status_code=409)

    # ---- info -----------------------------------------------------------------
    @app.get("/api/info")
    def info() -> dict[str, Any]:
        return {"version": __version__, "protocol_version": protocol.PROTOCOL_VERSION,
                "cases_dir": str(settings.cases), "runs_dir": str(settings.runs),
                "drafts_dir": str(settings.drafts), "agents": settings.agents,
                "targets_dir": str(settings.targets) if settings.targets else None,
                "allow_local": settings.allow_local}

    # ---- cases ----------------------------------------------------------------
    @app.get("/api/cases")
    def list_cases() -> list[dict[str, Any]]:
        return [e.summary(settings.cases) for e in cases.entries()]

    @app.get("/api/cases/{case_id}")
    def get_case(case_id: str) -> dict[str, Any]:
        e = cases.by_id(case_id)
        return {**e.summary(settings.cases), "yaml": e.path.read_text(), "world": e.case.world_data()}

    @app.put("/api/cases/{case_id}")
    def save_case(case_id: str, body: CaseText) -> dict[str, Any]:
        e = cases.by_id(case_id)
        c = cases.save(e.path, body.yaml, expect_id=case_id)
        return {"ok": True, "id": c.id}

    @app.post("/api/cases", status_code=201)
    def create_case(body: NewCase) -> dict[str, Any]:
        parts = [safe_name(p, "") for p in body.file.split("/")]
        parts[-1] = safe_name(parts[-1])
        path = settings.cases.joinpath(*parts)
        if path.exists():
            raise Conflict(f"{body.file} already exists")
        c = cases.save(path, body.yaml)
        return {"ok": True, "id": c.id, "file": str(path.relative_to(settings.cases))}

    @app.post("/api/validate")
    def validate(body: ValidateRequest) -> dict[str, Any]:
        source = settings.cases / (body.file or "new.yaml")
        case, errors = validate_text(body.yaml, source)
        clash = case is not None and case.id in cases.ids() and (
            body.file is None or cases.by_id(case.id).path.resolve() != source.resolve())
        if clash:
            errors = [f"id: another case already has id {case.id}"]
        return {"valid": not errors, "errors": errors, "id": case.id if case else None}

    # ---- drafts ---------------------------------------------------------------
    @app.get("/api/drafts")
    def list_drafts() -> list[dict[str, Any]]:
        return [e.summary(settings.drafts) for e in drafts.entries()]

    @app.get("/api/drafts/{file:path}")
    def get_draft(file: str) -> dict[str, Any]:
        path = drafts.by_file(file)
        return {"file": file, "yaml": path.read_text()}

    @app.put("/api/drafts/{file:path}")
    def save_draft(file: str, body: CaseText) -> dict[str, Any]:
        path = drafts.by_file(file)
        path.write_text(body.yaml)  # drafts may be invalid while being edited
        case, errors = validate_text(body.yaml, settings.cases / file)
        return {"ok": True, "valid": not errors, "errors": errors}

    @app.post("/api/drafts/{file:path}/approve")
    def approve_draft(file: str) -> dict[str, Any]:
        path = drafts.by_file(file)
        target = settings.cases / path.relative_to(settings.drafts)
        case, errors = validate_text(path.read_text(), target)  # fixtures resolve from the target folder
        if case is None:
            raise BadRequest("draft is not valid yet: " + "; ".join(errors))
        if case.id in cases.ids():
            raise Conflict(f"a case with id {case.id} already exists")
        moved = move_draft(path, settings.drafts, settings.cases)
        return {"ok": True, "id": case.id, "file": str(moved.relative_to(settings.cases))}

    @app.post("/api/drafts/{file:path}/reject")
    def reject(file: str) -> dict[str, Any]:
        path = drafts.by_file(file)
        kept = reject_draft(path, settings.drafts)
        return {"ok": True, "kept_as": str(kept.relative_to(settings.drafts))}

    # ---- runs -----------------------------------------------------------------
    @app.get("/api/runs")
    def list_runs() -> list[dict[str, Any]]:
        return runs.list()

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str) -> dict[str, Any]:
        return {"status": runs.status(run_id), "run": runs.get(run_id) if runs.status(run_id)["state"] == "done" else None}

    @app.get("/api/runs/{run_id}/status")
    def run_status(run_id: str) -> dict[str, Any]:
        return runs.status(run_id)

    @app.post("/api/runs", status_code=202)
    def start_run(body: RunRequest) -> dict[str, Any]:
        if body.agent not in settings.agents:
            raise BadRequest(f"agent {body.agent!r} is not allowed; start the workbench with --agent {body.agent}")
        valid = [e.case for e in cases.entries() if e.case]
        chosen = valid if not body.case_ids else [c for c in valid if c.id in body.case_ids]
        missing = set(body.case_ids) - {c.id for c in chosen}
        if missing:
            raise BadRequest(f"unknown or invalid cases: {', '.join(sorted(missing))}")
        if not chosen:
            raise BadRequest("no valid cases to run")
        try:
            factory = load_agent(body.agent)
        except (ImportError, AttributeError, ValueError) as e:
            raise BadRequest(f"cannot load agent {body.agent}: {e}")
        run_id = runs.new_id(body.agent)
        runs.write_status(run_id, {"state": "queued", "done": 0, "total": len(chosen), "agent": body.agent})

        def work() -> None:
            with lock:  # one run at a time keeps logs and CPU predictable
                results = []
                try:
                    for i, c in enumerate(chosen):
                        runs.write_status(run_id, {"state": "running", "done": i, "total": len(chosen),
                                                   "current": c.id, "agent": body.agent})
                        results.append(run_case(c, factory, body.trials))
                    report.write_all(results, body.agent, runs.path(run_id), set())
                    code = report.exit_code(results, set())
                    runs.write_status(run_id, {"state": "done", "done": len(chosen), "total": len(chosen),
                                               "agent": body.agent, "exit_code": code})
                except Exception as e:  # report lab errors instead of losing them
                    runs.write_status(run_id, {"state": "error", "done": len(results), "total": len(chosen),
                                               "agent": body.agent, "error": f"{type(e).__name__}: {e}",
                                               "trace": traceback.format_exc(limit=3)})

        threading.Thread(target=work, daemon=True).start()
        return {"id": run_id}

    # ---- Mode B ---------------------------------------------------------------
    from mtl.ui.servers import add_routes
    add_routes(app, settings.targets or settings.cases.parent / "targets",
               settings.server_runs or settings.runs.parent / "lab-server-runs", settings.allow_local)

    # ---- frontend -------------------------------------------------------------
    if (STATIC / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):  # noqa: ANN201
            if path.startswith("api/"):
                raise HTTPException(404)
            f = (STATIC / path).resolve()
            if path and f.is_file() and STATIC.resolve() in f.parents:
                return FileResponse(f)
            return FileResponse(STATIC / "index.html")

    return app


def serve(settings: Settings, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    import uvicorn
    if host not in ("127.0.0.1", "localhost"):
        print(f"warning: listening on {host}. The workbench has no login; anyone who can reach this port "
              "can read and change your cases.")
        ALLOWED_HOSTS.add(host)
    url = f"http://127.0.0.1:{port}/"
    print(f"MCP test lab workbench: {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(1.0, lambda: __import__("webbrowser").open(url)).start()
    uvicorn.run(create_app(settings), host=host, port=port, log_level="warning")
