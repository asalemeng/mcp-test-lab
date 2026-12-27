"""target.yaml: which server to test, how to start it, and who may do what."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from mtl.case import CaseError


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Start(Strict):
    command: str = Field(description="Command that starts the server; {port} is replaced by the URL's port")
    ready_timeout: float = 20.0


class Identity(Strict):
    tenant: str
    token: str | None = Field(None, description="Literal token: demo and test servers only")
    token_env: str | None = Field(None, description="Environment variable that holds the token")
    scopes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one_source(self) -> "Identity":
        if (self.token is None) == (self.token_env is None):
            raise ValueError("set exactly one of token or token_env")
        return self

    def secret(self) -> str:
        if self.token is not None:
            return self.token
        v = os.environ.get(self.token_env or "")
        if not v:
            raise CaseError(f"environment variable {self.token_env} is not set")
        return v


class Tenant(Strict):
    owns: dict[str, list[str]] = Field(default_factory=dict,
                                       description="Argument name -> IDs this tenant owns, e.g. invoice_id: [INV-1]")


class Target(Strict):
    name: str
    url: str
    start: Start | None = None
    allow_writes: bool = Field(False, description="Allow calls that create or change data (test servers only)")
    allow_destructive: bool = Field(False, description="Allow calls to destructive tools (test servers only)")
    identities: dict[str, Identity] = Field(default_factory=dict)
    tenants: dict[str, Tenant] = Field(default_factory=dict)
    write_scope: str | None = Field(None, description="Scope that state-changing tools require")
    examples: dict[str, dict[str, Any]] = Field(default_factory=dict, description="Valid arguments per tool")

    source: str | None = Field(None, exclude=True)

    @model_validator(mode="after")
    def _consistent(self) -> "Target":
        for name, ident in self.identities.items():
            if self.tenants and ident.tenant not in self.tenants:
                raise ValueError(f"identity {name} names unknown tenant {ident.tenant}")
        return self

    def admin_for(self, tenant: str) -> tuple[str, Identity] | None:
        """An identity of this tenant that holds the write scope (or any, if none is defined)."""
        cands = [(n, i) for n, i in self.identities.items() if i.tenant == tenant]
        full = [c for c in cands if not self.write_scope or self.write_scope in c[1].scopes]
        return (full or cands or [None])[0]

    def readers(self) -> list[tuple[str, Identity]]:
        if not self.write_scope:
            return []
        return [(n, i) for n, i in self.identities.items() if self.write_scope not in i.scopes]

    def handle_params(self) -> set[str]:
        return {p for t in self.tenants.values() for p in t.owns}


def load_target(path: str | Path) -> Target:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text())
        t = Target.model_validate(raw)
    except (yaml.YAMLError, ValidationError) as e:
        raise CaseError(f"{path}: invalid target\n  {e}") from e
    t.source = str(path)
    return t
