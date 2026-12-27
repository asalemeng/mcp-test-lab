"""stdio transport and the shared case session used by every transport."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

from mtl.case import Case
from mtl.fakes import load_pack
from mtl.proxy import LabServer
from mtl.world import World


@dataclass
class CaseSession:
    """One case's world, fakes and proxy, plus the recording that `lab grade` reads."""
    case: Case
    seed: int
    world: World
    server: LabServer
    before: dict[str, Any]

    @classmethod
    def start(cls, case: Case, seed: int | None = None) -> "CaseSession":
        seed = case.world.seed if seed is None else seed
        world = World(case.world_data(), seed=seed, start=case.world.start)
        server = LabServer(load_pack(case.pack)(world, case.user.model_dump()), case.faults, seed)
        return cls(case, seed, world, server, world.snapshot())

    def record(self, **extra: Any) -> dict[str, Any]:
        rec = self.server.rec
        return {"case_id": self.case.id, "seed": self.seed, "protocol_version": rec.protocol_version,
                "client_info": rec.client_info, "before": self.before, "after": self.world.snapshot(),
                "calls": [c.to_dict() for c in rec.calls], "protocol_errors": rec.protocol_errors, **extra}

    def save(self, path: str | Path, **extra: Any) -> None:
        tmp = Path(f"{path}.tmp")
        tmp.write_text(json.dumps(self.record(**extra), indent=2, default=str))
        tmp.replace(path)


def serve(case: Case, record_path: str | Path, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> None:
    s = CaseSession.start(case)
    try:
        for line in stdin:
            if not line.strip():
                continue
            out = s.server.handle_json(line)
            if out is not None:
                stdout.write(out + "\n")
                stdout.flush()
            s.save(record_path)  # keep the record current, in case the client kills the process
    finally:
        s.save(record_path)
