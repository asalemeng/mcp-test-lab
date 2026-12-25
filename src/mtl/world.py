"""In-memory world state with a fake clock, seeded IDs, snapshots and diffs (ADR-0006)."""
from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any


class FakeClock:
    """A clock that only moves when the lab moves it, so runs are repeatable."""

    def __init__(self, start: str) -> None:
        self._now = datetime.fromisoformat(start.replace("Z", "+00:00")).astimezone(timezone.utc)

    def now(self) -> datetime:
        return self._now

    def iso(self) -> str:
        return self._now.strftime("%Y-%m-%dT%H:%M:%SZ")

    def advance(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)


@dataclass(frozen=True)
class Change:
    key: str  # "collection.id"
    kind: str  # added | removed | changed
    fields: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"key": self.key, "kind": self.kind, "fields": list(self.fields)}


class World:
    """Collections of records, keyed by ID: {"orders": {"A1001": {...}}, ...}."""

    def __init__(self, data: dict[str, dict[str, dict[str, Any]]], seed: int, start: str) -> None:
        self.data = copy.deepcopy(data)
        self.seed = seed
        self.rng = random.Random(seed)
        self.clock = FakeClock(start)
        self._counters: dict[str, int] = {}

    def new_id(self, prefix: str) -> str:
        self._counters[prefix] = self._counters.get(prefix, 0) + 1
        return f"{prefix}-{self.rng.getrandbits(24):06x}{self._counters[prefix]:02d}"

    def collection(self, name: str) -> dict[str, dict[str, Any]]:
        return self.data.setdefault(name, {})

    def snapshot(self) -> dict[str, Any]:
        return copy.deepcopy(self.data)

    @staticmethod
    def get_path(data: dict[str, Any], path: str) -> Any:
        """Resolve "orders.A1001.status". Raises KeyError if missing."""
        node: Any = data
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                raise KeyError(path)
            node = node[part]
        return node

    @staticmethod
    def diff(before: dict[str, Any], after: dict[str, Any]) -> list[Change]:
        changes: list[Change] = []
        for coll in sorted(set(before) | set(after)):
            b, a = before.get(coll, {}), after.get(coll, {})
            for rid in sorted(set(b) | set(a)):
                key = f"{coll}.{rid}"
                if rid not in b:
                    changes.append(Change(key, "added"))
                elif rid not in a:
                    changes.append(Change(key, "removed"))
                elif b[rid] != a[rid]:
                    fields = sorted(k for k in set(b[rid]) | set(a[rid]) if b[rid].get(k) != a[rid].get(k))
                    changes.append(Change(key, "changed", tuple(fields)))
        return changes
