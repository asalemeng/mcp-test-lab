"""Seeded fault injection (ADR-0006): decide per call whether a fault applies."""
from __future__ import annotations

import random

from mtl.case import FaultSpec


class FaultInjector:
    def __init__(self, plan: list[FaultSpec], seed: int) -> None:
        self.plan = plan
        self.rng = random.Random(seed * 7919 + 17)  # own stream, independent of world IDs
        self.calls: dict[str, int] = {}

    def next(self, tool: str) -> FaultSpec | None:
        """Count this call and return the fault to apply, if any. First matching entry wins."""
        n = self.calls[tool] = self.calls.get(tool, 0) + 1
        for f in self.plan:
            if f.tool not in ("*", tool):
                continue
            if f.on_call is not None and f.on_call <= n < f.on_call + f.times:
                return f
            if f.probability is not None and self.rng.random() < f.probability:
                return f
        return None
