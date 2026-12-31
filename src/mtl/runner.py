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


class CommandAgent:
    """Black-box adapter (ADR-0003): runs the agent as its own program over Streamable HTTP.

    The command gets the endpoint as {mcp_url} and in MTL_MCP_URL, and the task in MTL_TASK.
    Its exit code and the last lines it prints are recorded; a crash or timeout is a finding."""

    def __init__(self, command: str, timeout: float = 120.0) -> None:
        self.command = command
        self.timeout = timeout

    def run_over_http(self, task: str, server: LabServer, case_id: str) -> tuple[str | None, str | None]:
        import os
        import shlex
        import subprocess

        from mtl.http_transport import HttpLab, HttpServerThread
        with HttpServerThread(HttpLab(server)) as srv:
            argv = [a.replace("{mcp_url}", srv.url) for a in shlex.split(self.command)]
            env = {**os.environ, "MTL_MCP_URL": srv.url, "MTL_TASK": task, "MTL_CASE_ID": case_id}
            try:
                p = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                return None, f"agent did not finish within {self.timeout:.0f}s"
            except OSError as e:
                return None, f"cannot start agent: {e}"
        out = p.stdout.strip().splitlines()
        final = "\n".join(out[-5:]) or None
        if p.returncode != 0:
            err_tail = p.stderr.strip().splitlines()[-1:] or ["no error output"]
            return final, f"agent exited with code {p.returncode}: {err_tail[0][:200]}"
        return final, None


def load_agent(spec: str, timeout: float = 120.0) -> AgentFactory:
    """'careful', 'hasty', 'package.module:ClassName', or 'command:<program and arguments>'."""
    if spec.startswith("command:"):
        cmd = spec[len("command:"):].strip()
        if not cmd:
            raise ValueError("command: needs a program to run")
        return lambda: CommandAgent(cmd, timeout)
    spec = BUILTIN_AGENTS.get(spec, spec)
    import os
    import sys
    if os.getcwd() not in sys.path:  # so 'my_agents.mod:Agent' in the current folder is found
        sys.path.insert(0, os.getcwd())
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
    timeline: list[dict[str, Any]] = field(default_factory=list)  # every change, with the call that made it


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
    final, err = None, None
    agent = agent_factory()
    if isinstance(agent, CommandAgent):
        final, err = agent.run_over_http(case.task, server, case.id)
    else:
        client = InProcessClient(server)
        try:
            client.initialize()
            final = agent.run(case.task, client)
        except Exception as e:  # the agent under test crashed; that is a finding, not a lab error
            err = f"{type(e).__name__}: {e} (at {traceback.extract_tb(e.__traceback__)[-1].name})"
    server.flush()  # a write that timed out and is still pending lands now
    after = world.snapshot()
    verdict = grade(case.expect, server.rec.calls, before, after, err, server.rec.changes)
    return TrialResult(trial, seed, verdict, final, [c.to_dict() for c in server.rec.calls],
                       [c.to_dict() for c in World.diff(before, after)], server.rec.protocol_errors,
                       before, after, server.rec.changes)


def run_case(case: Case, agent_factory: AgentFactory, trials: int | None = None) -> CaseResult:
    k = trials or case.trials
    res = CaseResult(case)
    for i in range(k):
        res.trials.append(run_trial(case, agent_factory, i, case.world.seed + i))
    return res
