from pathlib import Path

import pytest

from mtl.case import Case, collect_cases
from mtl.fakes.ecommerce import Toolset
from mtl.proxy import LabServer
from mtl.world import World

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "examples" / "cases"


@pytest.fixture
def cases() -> dict[str, Case]:
    return {c.id: c for c in collect_cases([CASES])}


@pytest.fixture
def ec001(cases) -> Case:
    return cases["EC-001"]


def make_server(case: Case, faults=None, seed: int = 1) -> LabServer:
    world = World(case.world_data(), seed=seed, start=case.world.start)
    return LabServer(Toolset(world, case.user.model_dump()), case.faults if faults is None else faults, seed)
