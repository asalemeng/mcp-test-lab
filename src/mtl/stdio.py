"""stdio transport: `lab serve` lets any MCP client (Claude Desktop, an SDK agent) connect."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TextIO

from mtl.case import Case
from mtl.fakes import load_pack
from mtl.proxy import LabServer
from mtl.world import World


def serve(case: Case, record_path: str | Path, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> None:
    seed = case.world.seed
    world = World(case.world_data(), seed=seed, start=case.world.start)
    server = LabServer(load_pack(case.pack)(world, case.user.model_dump()), case.faults, seed)
    before = world.snapshot()

    def save() -> None:
        Path(record_path).write_text(json.dumps({
            "case_id": case.id, "seed": seed, "protocol_version": server.rec.protocol_version,
            "client_info": server.rec.client_info, "before": before, "after": world.snapshot(),
            "calls": [c.to_dict() for c in server.rec.calls], "protocol_errors": server.rec.protocol_errors,
        }, indent=2, default=str))

    try:
        for line in stdin:
            if not line.strip():
                continue
            out = server.handle_json(line)
            if out is not None:
                stdout.write(out + "\n")
                stdout.flush()
            save()  # keep the record current, in case the client kills the process
    finally:
        save()
