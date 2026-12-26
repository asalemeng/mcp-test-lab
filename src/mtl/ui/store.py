"""File-backed stores for cases, drafts and runs. All paths are resolved inside their folder."""
from __future__ import annotations

import json
import re
import secrets
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mtl.case import Case, CaseError, parse_case

SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class BadRequest(Exception):
    pass


def safe_name(name: str, suffix: str = ".yaml") -> str:
    if not SAFE_NAME.match(name) or ".." in name:
        raise BadRequest(f"invalid name: {name!r}")
    return name if name.endswith(suffix) else name + suffix


def _inside(root: Path, path: Path) -> Path:
    root, path = root.resolve(), path.resolve()
    if root != path and root not in path.parents:
        raise BadRequest("path outside the allowed folder")
    return path


@dataclass
class Entry:
    path: Path
    case: Case | None
    error: str | None

    def summary(self, root: Path) -> dict[str, Any]:
        c = self.case
        return {
            "id": c.id if c else None, "file": str(self.path.relative_to(root)),
            "title": c.title if c else None, "provenance": c.provenance if c else None,
            "characterisation": c.characterisation if c else False,
            "traces_to": c.traces_to if c else [], "tags": c.tags if c else [],
            "trials": c.trials if c else None, "pack": c.pack if c else None,
            "faults": len(c.faults) if c else 0, "valid": c is not None, "error": self.error,
        }


def validate_text(text: str, source: Path) -> tuple[Case | None, list[str]]:
    try:
        case = parse_case(text, source)
        case.world_data()  # the fixture must load too
        return case, []
    except CaseError as e:
        return None, str(e).splitlines()[1:] or [str(e)]
    except (OSError, ValueError) as e:
        return None, [f"fixture: {e}"]


class CaseFolder:
    """A folder of YAML case files (cases or drafts)."""

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def entries(self) -> list[Entry]:
        out = []
        for f in sorted(self.root.rglob("*.yaml")):
            if any(part.startswith(".") for part in f.relative_to(self.root).parts):
                continue
            case, errors = validate_text(f.read_text(), f)
            out.append(Entry(f, case, "\n".join(errors) or None))
        return out

    def by_id(self, case_id: str) -> Entry:
        for e in self.entries():
            if e.case and e.case.id == case_id:
                return e
        raise NotFound(f"case {case_id} not found")

    def by_file(self, rel: str) -> Path:
        path = _inside(self.root, self.root / rel)
        if not path.is_file() or path.suffix != ".yaml":
            raise NotFound(f"file {rel} not found")
        return path

    def ids(self) -> set[str]:
        return {e.case.id for e in self.entries() if e.case}

    def save(self, path: Path, text: str, expect_id: str | None = None) -> Case:
        path = _inside(self.root, path)
        case, errors = validate_text(text, path)
        if case is None:
            raise BadRequest("; ".join(errors))
        if expect_id and case.id != expect_id:
            raise BadRequest(f"the id in the file ({case.id}) must stay {expect_id}")
        others = {e.case.id for e in self.entries() if e.case and e.path.resolve() != path.resolve()}
        if case.id in others:
            raise Conflict(f"another case already has id {case.id}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return case


class RunStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def new_id(self, agent: str) -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        short = re.sub(r"[^A-Za-z0-9]+", "-", agent.split(":")[-1]).strip("-").lower()[:24] or "agent"
        return f"{stamp}-{short}-{secrets.token_hex(2)}"

    def path(self, run_id: str) -> Path:
        if not SAFE_NAME.match(run_id):
            raise BadRequest("invalid run id")
        return _inside(self.root, self.root / run_id)

    def write_status(self, run_id: str, status: dict[str, Any]) -> None:
        p = self.path(run_id)
        p.mkdir(parents=True, exist_ok=True)
        tmp = p / f".status.{secrets.token_hex(4)}.tmp"
        tmp.write_text(json.dumps(status))
        tmp.replace(p / "status.json")  # atomic: readers never see a half-written file

    def status(self, run_id: str) -> dict[str, Any]:
        p = self.path(run_id)
        if (p / "status.json").exists():
            return json.loads((p / "status.json").read_text())
        if (p / "run.json").exists():
            return {"state": "done"}
        raise NotFound(f"run {run_id} not found")

    def get(self, run_id: str) -> dict[str, Any]:
        p = self.path(run_id) / "run.json"
        if not p.exists():
            raise NotFound(f"run {run_id} has no results yet")
        return json.loads(p.read_text())

    def list(self) -> list[dict[str, Any]]:
        out = []
        for d in sorted((x for x in self.root.iterdir() if x.is_dir()), reverse=True):
            item: dict[str, Any] = {"id": d.name}
            try:
                item.update(self.status(d.name))
            except (NotFound, BadRequest, json.JSONDecodeError):
                continue
            rj = d / "run.json"
            if rj.exists():
                data = json.loads(rj.read_text())
                item.update({"agent": data["agent"], "created_at": data["created_at"],
                             "summary": data["summary"], "cases": len(data["cases"])})
            out.append(item)
        return out


def move_draft(draft: Path, drafts_root: Path, cases_root: Path) -> Path:
    target = cases_root / draft.relative_to(drafts_root)
    if target.exists():
        raise Conflict(f"{target.relative_to(cases_root)} already exists in the case folder")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(draft), target)
    return target


def reject_draft(draft: Path, drafts_root: Path) -> Path:
    rejected = drafts_root / ".rejected"
    rejected.mkdir(exist_ok=True)
    target = rejected / f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{draft.name}"
    shutil.move(str(draft), target)
    return target
