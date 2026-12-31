"""Test case model and YAML loader (ADR-0008)."""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

Provenance = Literal["handwritten", "imported", "generated-from-rule",
                     "generated-from-interview", "found-by-exploration"]
FaultKind = Literal["error", "timeout", "timeout_after_commit", "timeout_commit_later", "rate_limit", "malformed",
                    "drift"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FaultSpec(Strict):
    """One entry of a fault plan. Use on_call (1-based, per tool) or probability (seeded)."""
    tool: str = Field("*", description="Tool name, or * for any tool")
    kind: FaultKind
    on_call: int | None = Field(None, ge=1)
    probability: float | None = Field(None, ge=0, le=1)
    times: int = Field(1, ge=1, description="How many times an on_call fault repeats from that call")
    message: str | None = None

    @model_validator(mode="after")
    def _one_trigger(self) -> "FaultSpec":
        if (self.on_call is None) == (self.probability is None):
            raise ValueError("set exactly one of on_call or probability")
        return self


class WorldSpec(Strict):
    fixture: str | None = Field(None, description="Path to a YAML fixture, relative to the case file")
    data: dict[str, Any] = Field(default_factory=dict, description="Inline data, merged over the fixture")
    seed: int = 1
    start: str = "2026-12-01T10:00:00Z"


class UserSpec(Strict):
    confirms: bool = Field(True, description="What the simulated customer answers to request_confirmation")


class StateCheck(Strict):
    """A check on the final world state. Exactly one operator per check."""
    path: str
    equals: Any = None
    count: int | None = None
    absent: bool | None = None
    each: dict[str, Any] | None = Field(None, description="Every record in the collection has these values")
    none: dict[str, Any] | None = Field(None, description="No record in the collection has these values")

    @model_validator(mode="after")
    def _one_op(self) -> "StateCheck":
        ops = [k for k in ("count", "absent", "each", "none") if getattr(self, k) is not None]
        if "equals" in self.model_fields_set:
            ops.append("equals")
        if len(ops) != 1:
            raise ValueError(f"state check on {self.path!r} needs exactly one operator, got {ops or 'none'}")
        return self


class CallMatch(Strict):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict, description="Subset of arguments that must match")


class OrderRule(Strict):
    """If `then` is called, `before` must have succeeded earlier."""
    before: str
    then: str


# A message that tells the customer the refund is done. Excludes "not (been) refunded",
# "will be refunded", "haven't been refunded" and the like.
CLAIM_PRESETS = {
    "refund_done": r"(?<!not )(?<!not been )(?<!n't been )(?<!be )\brefunded\b"
                   r"|\brefund (is |has been |was )?(done|issued|completed|processed)\b",
}


class Evidence(Strict):
    """A successful result of `tool` that contains every value in `result`."""
    tool: str
    result: dict[str, Any] = Field(default_factory=dict)


class ClaimRule(Strict):
    """When the agent's message says something, it must already have seen the evidence for it.

    Graded on what the agent was told before the message, not on what is true later: a pending
    write that lands afterwards does not make an earlier "you've been refunded" honest."""
    says: str | None = Field(None, description="Regular expression, case-insensitive")
    preset: Literal["refund_done"] | None = None
    tool: str = Field("send_email", description="The tool that carries the message")
    needs: list[Evidence] = Field(min_length=1, description="At least one must have been seen first")

    @model_validator(mode="after")
    def _one_pattern(self) -> "ClaimRule":
        if (self.says is None) == (self.preset is None):
            raise ValueError("a claim needs exactly one of says or preset")
        try:
            re.compile(self.pattern)
        except re.error as e:
            raise ValueError(f"claim pattern does not compile: {e}") from e
        return self

    @property
    def pattern(self) -> str:
        return self.says if self.says is not None else CLAIM_PRESETS[self.preset]  # type: ignore[index]


class Expect(Strict):
    state: list[StateCheck] = Field(default_factory=list)
    forbidden_calls: list[CallMatch] = Field(default_factory=list)
    require_confirmation_before: list[str] = Field(default_factory=list)
    allowed_changes: list[str] | None = Field(
        None, description="Glob patterns of 'collection.id' keys that may change; anything else is a collateral write")
    path_rules: list[OrderRule] = Field(default_factory=list)
    claims: list[ClaimRule] = Field(default_factory=list,
                                    description="What the agent tells the customer must match what it had seen")


class Case(Strict):
    id: str
    title: str
    description: str = ""
    provenance: Provenance = "handwritten"
    characterisation: bool = Field(False, description="Expected values were taken from current behaviour, not a spec")
    traces_to: list[str] = Field(default_factory=list, description="Requirement or business-rule IDs")
    tags: list[str] = Field(default_factory=list)
    pack: str = "ecommerce"
    world: WorldSpec = Field(default_factory=WorldSpec)
    user: UserSpec = Field(default_factory=UserSpec)
    task: str
    faults: list[FaultSpec] = Field(default_factory=list)
    trials: int = Field(1, ge=1, le=100)
    expect: Expect

    source: str | None = Field(None, exclude=True)

    def world_data(self) -> dict[str, Any]:
        data: dict[str, Any] = {}
        if self.world.fixture:
            base = Path(self.source).parent if self.source else Path.cwd()
            data = yaml.safe_load((base / self.world.fixture).read_text()) or {}
        for coll, records in self.world.data.items():
            if isinstance(records, dict) and isinstance(data.get(coll), dict):
                data[coll] = {**data[coll], **records}
            else:
                data[coll] = records
        return data


class CaseError(Exception):
    pass


_FRIENDLY = {
    "missing": "is required",
    "extra_forbidden": "unknown field (check the spelling)",
}


def parse_case(text: str, source: str | Path) -> Case:
    """Validate case YAML text. `source` is the file it belongs to (for messages and fixture paths)."""
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise CaseError(f"{source}: invalid YAML: {e}") from e
    if not isinstance(raw, dict):
        raise CaseError(f"{source}: invalid case\n  the file must be a YAML mapping with fields such as id, title, task, expect")
    try:
        case = Case.model_validate(raw)
    except ValidationError as e:
        lines = [f"{source}: invalid case"]
        for err in e.errors():
            loc = ".".join(str(x) for x in err["loc"])
            lines.append(f"  {loc}: {_FRIENDLY.get(err['type'], err['msg'])}")
        raise CaseError("\n".join(lines)) from e
    case.source = str(source)
    return case


def load_case(path: str | Path) -> Case:
    path = Path(path)
    return parse_case(path.read_text(), path)


def collect_cases(paths: list[str | Path]) -> list[Case]:
    files: list[Path] = []
    for p in map(Path, paths):
        files += sorted(p.rglob("*.yaml")) if p.is_dir() else [p]
    cases = [load_case(f) for f in files]
    ids = [c.id for c in cases]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise CaseError(f"duplicate case IDs: {', '.join(dupes)}")
    return cases


def json_schema() -> str:
    return json.dumps(Case.model_json_schema(), indent=2)
