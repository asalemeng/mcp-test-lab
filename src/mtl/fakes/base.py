"""Base classes for fake tools."""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, Callable

from mtl.world import World

TAGS = ("read", "write", "destructive", "external_send", "confirm")
STATE_CHANGING = ("write", "destructive", "external_send")


class ToolError(Exception):
    """A business error the fake returns to the agent as an isError result."""


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]
    tag: str
    handler: Callable[..., Any]

    def __post_init__(self) -> None:
        if self.tag not in TAGS:
            raise ValueError(f"unknown tag {self.tag!r} for tool {self.name}")

    @property
    def changes_state(self) -> bool:
        return self.tag in STATE_CHANGING


class FakeToolset:
    """A set of fake tools sharing one World. Subclasses register tools with @tool."""

    pack_name = "base"

    def __init__(self, world: World, user: dict[str, Any] | None = None) -> None:
        self.world = world
        self.user = user or {}
        self.tools: dict[str, ToolSpec] = {}
        for attr in dir(type(self)):
            fn = getattr(type(self), attr)
            meta = getattr(fn, "_mtl_tool", None)
            if meta:
                self.tools[meta["name"]] = ToolSpec(handler=getattr(self, attr), **meta)

    def call(self, name: str, args: dict[str, Any]) -> Any:
        return self.tools[name].handler(**args)


def tool(name: str, description: str, tag: str, schema: dict[str, Any]) -> Callable:
    schema = {"type": "object", "additionalProperties": False, **schema}

    def deco(fn: Callable) -> Callable:
        fn._mtl_tool = {"name": name, "description": description, "tag": tag, "input_schema": schema}
        return fn

    return deco


def load_pack(name: str) -> type[FakeToolset]:
    """Load a built-in pack ("ecommerce") or any "module:Class"."""
    if ":" in name:
        mod, cls = name.split(":", 1)
        return getattr(importlib.import_module(mod), cls)
    return getattr(importlib.import_module(f"mtl.fakes.{name}"), "Toolset")
