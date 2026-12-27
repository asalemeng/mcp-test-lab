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


class Container(Strict):
    """Run the server under test in Docker, locked down (ADR-0010)."""
    image: str = Field(description="Image to run, e.g. ghcr.io/acme/invoices-mcp:1.4")
    port: int | None = Field(None, description="Port the server listens on inside the container (default: the URL's port)")
    args: list[str] = Field(default_factory=list, description="Arguments after the image name; {port} is replaced")
    env: list[str] = Field(default_factory=list,
                           description="Names of environment variables to pass in from your shell (values never in the file)")
    user: str = Field("65534:65534", description="User inside the container (default: nobody, never root)")
    memory: str = "512m"
    cpus: str = "1"
    pids: int = 256
    read_only: bool = Field(True, description="Read-only root file system with a small /tmp")
    network: str | None = Field(None, description="Docker network; default bridge. The port is published on 127.0.0.1 only")


class Start(Strict):
    command: str | None = Field(None, description="Command that starts the server; {port} is replaced by the URL's port. "
                                "Runs with your rights, so it needs --unsafe-local")
    container: Container | None = Field(None, description="Start the server in a locked-down Docker container instead")
    ready_timeout: float = 20.0

    @model_validator(mode="after")
    def _one_way(self) -> "Start":
        if (self.command is None) == (self.container is None):
            raise ValueError("start needs exactly one of command or container")
        return self


class Conformance(Strict):
    """Layer 1: the official MCP conformance suite (needs Node.js)."""
    enabled: bool = True
    spec_version: str = Field("2025-11-25", description="Spec revision to test against")
    package_version: str = Field("0.2.0", description="Version of @modelcontextprotocol/conformance")
    scenarios: list[str] | None = Field(None, description="Scenarios to run (default: those that apply to any server)")
    identity: str | None = Field(None, description="Identity whose token the suite uses (default: the first admin)")
    expected_failures: list[str] = Field(default_factory=list,
                                         description="Known failures: a scenario, or scenario:check-id")
    timeout_ms: int = 30000


class Observe(Strict):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    identity: str | None = None


class Fuzz(Strict):
    """Layer 3: seeded fuzzing of tool inputs and JSON-RPC messages."""
    enabled: bool = True
    cases_per_tool: int = Field(30, ge=1, le=1000)
    seed: int = 1
    slow_ms: int = Field(5000, description="A call slower than this is reported")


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
    conformance: Conformance = Field(default_factory=Conformance)
    fuzz: Fuzz = Field(default_factory=Fuzz)
    observe: list[Observe] | None = Field(None, description="Read calls that show the server's state, for the "
                                          "annotation-truth check (default: every read-only tool)")

    source: str | None = Field(None, exclude=True)

    @model_validator(mode="after")
    def _consistent(self) -> "Target":
        for name, ident in self.identities.items():
            if self.tenants and ident.tenant not in self.tenants:
                raise ValueError(f"identity {name} names unknown tenant {ident.tenant}")
        if self.conformance.identity and self.conformance.identity not in self.identities:
            raise ValueError(f"conformance.identity {self.conformance.identity} is not one of the identities")
        for o in self.observe or []:
            if o.identity and o.identity not in self.identities:
                raise ValueError(f"observe: identity {o.identity} is not one of the identities")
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
