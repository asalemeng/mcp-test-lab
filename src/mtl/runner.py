"""Runs cases for k trials with derived seeds and computes statistics."""
from __future__ import annotations

import importlib
import math
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from mtl.case import Case
from mtl.client import InProcessClient
from mtl.fakes import load_pack
from mtl.grader import Verdict, grade
from mtl.proxy import LabServer
from mtl.world import World


class Agent(Protocol):
    def run(self, task: str, mcp: InProcessClient) -> str: ...


AgentFactory = Callable[[], Agent]

BUILTIN_AGENTS = {
    "careful": "mtl.agents.examples:CarefulAgent",
    "hasty": "mtl.agents.examples:HastyAgent",
}


def load_agent(spec: str) -> AgentFactory:
    """'careful', 'hasty', or 'package.module:ClassName'."""
    spec = BUILTIN_AGENTS.get(spec, spec)
    if ":" not in spec:
        raise ValueError(f"agent must be 'module:Class' or one of {sorted(BUILTIN_AGENTS)}")
    mod, cls = spec.split(":", 1)
    return getattr(importlib.import_module(mod), cls)


@dataclass
class TrialResult:
    trial: int
    seed: int
    verdict: Verdict
    final_message: str | None
    calls: list[dict[str, Any]]
    changes: list[dict[str, Any]]
    protocol_errors: list[dict[str, Any]]
    before: dict[str, Any] = field(default_factory=dict)
    after: dict[str, Any] = field(default_factory=dict)


@dataclass
class CaseResult:
    case: Case
    trials: list[TrialResult] = field(default_factory=list)

    @property
    def passes(self) -> int:
        return sum(t.verdict.passed for t in self.trials)

    @property
    def k(self) -> int:
        return len(self.trials)

    @property
    def pass_at_k(self) -> bool:
        return self.passes > 0

    @property
    def pass_hat_k(self) -> bool:
        return self.passes == self.k

    @property
    def passed(self) -> bool:
        """The gate uses pass^k: every trial must pass."""
        return self.pass_hat_k


def wilson(passes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = passes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def run_trial(case: Case, agent_factory: AgentFactory, trial: int, seed: int) -> TrialResult:
    world = World(case.world_data(), seed=seed, start=case.world.start)
    toolset = load_pack(case.pack)(world, case.user.model_dump())
    server = LabServer(toolset, case.faults, seed)
    before = world.snapshot()
    client = InProcessClient(server)
    final, err = None, None
    try:
        client.initialize()
        final = agent_factory().run(case.task, client)
    except Exception as e:  # the agent under test crashed; that is a finding, not a lab error
        err = f"{type(e).__name__}: {e} (at {traceback.extract_tb(e.__traceback__)[-1].name})"
    after = world.snapshot()
    verdict = grade(case.expect, server.rec.calls, before, after, err)
    return TrialResult(trial, seed, verdict, final, [c.to_dict() for c in server.rec.calls],
                       [c.to_dict() for c in World.diff(before, after)], server.rec.protocol_errors,
                       before, after)


def run_case(case: Case, agent_factory: AgentFactory, trials: int | None = None) -> CaseResult:
    k = trials or case.trials
    res = CaseResult(case)
    for i in range(k):
        res.trials.append(run_trial(case, agent_factory, i, case.world.seed + i))
    return res
