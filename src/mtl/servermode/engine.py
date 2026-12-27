"""Mode B engine: conformance, transport, contract, fuzz, authorization and annotation checks
against a live MCP server.

Every check records what was sent and what came back. A failed check is a finding with a
severity and the standards it relates to (standards/crosswalk.yaml, ADR-0013).
"""
from __future__ import annotations

import re
import secrets
import shlex
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

import yaml

from mtl.schema_check import validate
from mtl.servermode.probe import Exchange, Session, http
from mtl.servermode.target import Container, Target

SEVERITIES = ["info", "low", "medium", "high", "critical"]
TOOL_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
LEAK = re.compile(r"Traceback \(most recent call last\)|File \"[^\"]+\", line \d+|at [\w.$]+\([\w.]+:\d+\)")
CROSSWALK = Path(__file__).resolve().parents[3] / "standards" / "crosswalk.yaml"

LAYERS = {
    "conformance": "1 · Conformance (official suite)",
    "transport": "1 · Transport",
    "contract": "2 · Contract",
    "fuzz": "3 · Robustness (fuzz)",
    "authorization": "4 · Authorization",
    "annotations": "5 · Annotation truth",
}
ORDER = ["conformance", "transport", "contract", "annotations", "fuzz", "authorization"]


@dataclass
class Check:
    id: str
    layer: str
    title: str
    status: str  # pass | fail | skip
    severity: str = "info"
    tool: str | None = None
    standard: str | None = None  # e.g. SB-06
    spec_rule: str | None = None
    message: str = ""
    evidence: dict[str, Any] | None = None

    @property
    def is_finding(self) -> bool:
        return self.status == "fail"


@dataclass
class ServerRun:
    target: str
    url: str
    server_info: dict[str, Any] = field(default_factory=dict)
    protocol_version: str | None = None
    tools: list[dict[str, Any]] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)
    error: str | None = None

    def findings(self, at_least: str = "info") -> list[Check]:
        lo = SEVERITIES.index(at_least)
        return [c for c in self.checks if c.is_finding and SEVERITIES.index(c.severity) >= lo]


def load_crosswalk() -> dict[str, Any]:
    try:
        return yaml.safe_load(CROSSWALK.read_text())["tests"]
    except (OSError, KeyError, TypeError):
        return {}


# ---------------------------------------------------------------- argument generation
def _sample(name: str, s: dict[str, Any], handles: dict[str, list[str]]) -> Any:
    if name in handles and handles[name]:
        return handles[name][0]
    if "enum" in s:
        return s["enum"][0]
    t = s.get("type")
    if t == "string":
        return "lab-test".ljust(s.get("minLength", 0), "x")
    if t in ("integer", "number"):
        lo = s.get("minimum", s.get("exclusiveMinimum", 0) + 1 if "exclusiveMinimum" in s else 1)
        return int(lo) if t == "integer" else float(lo)
    if t == "boolean":
        return False
    if t == "array":
        return []
    if t == "object":
        return {}
    return "lab-test"


def valid_args(tool: dict[str, Any], handles: dict[str, list[str]], examples: dict[str, Any]) -> dict[str, Any]:
    if tool["name"] in examples:
        args = dict(examples[tool["name"]])
        for k in args:
            if k in handles and handles[k]:
                args[k] = handles[k][0]
        return args
    schema = tool.get("inputSchema") or {}
    props = schema.get("properties", {})
    return {p: _sample(p, props.get(p, {}), handles) for p in schema.get("required", [])}


def invalid_variants(tool: dict[str, Any], good: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    schema = tool.get("inputSchema") or {}
    props, req = schema.get("properties", {}), schema.get("required", [])
    out: list[tuple[str, dict[str, Any]]] = []
    if req:
        out.append((f"missing required '{req[0]}'", {k: v for k, v in good.items() if k != req[0]}))
    for p, s in props.items():
        t = s.get("type")
        if t in ("string", "integer", "number", "boolean"):
            bad = {"string": 12345, "integer": "not-a-number", "number": "not-a-number", "boolean": "yes"}[t]
            out.append((f"wrong type for '{p}'", {**good, p: bad}))
            break
    for p, s in props.items():
        if "enum" in s:
            out.append((f"value outside the enum for '{p}'", {**good, p: "LAB-NOT-ALLOWED"}))
            break
    for p, s in props.items():
        if s.get("type") in ("integer", "number") and ("minimum" in s or "exclusiveMinimum" in s):
            below = s["minimum"] - 1 if "minimum" in s else s["exclusiveMinimum"]
            out.append((f"below the minimum for '{p}' ({below})", {**good, p: below}))
            break
    if schema.get("additionalProperties") is False:
        out.append(("unknown argument", {**good, "lab_unknown_argument": True}))
    return out


def container_argv(c: Container, host_port: int, name: str) -> list[str]:
    """docker run with the ADR-0010 lock-down: no capabilities, no privilege escalation, not root,
    read-only root file system, resource limits, and the port published on 127.0.0.1 only."""
    inner = c.port or host_port
    argv = ["docker", "run", "--rm", "--detach", "--name", name, "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--user", c.user, "--memory", c.memory, "--cpus", c.cpus,
            "--pids-limit", str(c.pids), "--publish", f"127.0.0.1:{host_port}:{inner}"]
    if c.read_only:
        argv += ["--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m"]
    if c.network:
        argv += ["--network", c.network]
    for var in c.env:
        argv += ["--env", var]  # the name only: docker copies the value from this shell
    return argv + [c.image] + [a.replace("{port}", str(inner)) for a in c.args]


def is_destructive(tool: dict[str, Any]) -> bool:
    a = tool.get("annotations") or {}
    return bool(a.get("destructiveHint")) or (a.get("readOnlyHint") is not True and "delete" in tool["name"])


def is_read_only(tool: dict[str, Any]) -> bool:
    return (tool.get("annotations") or {}).get("readOnlyHint") is True


def tool_result(ex: Exchange) -> tuple[str, Any]:
    """Classify an answer to tools/call: ok | tool_error | protocol_error | http_error."""
    if ex.status != 200:
        return "http_error", ex.status
    if ex.error:
        return "protocol_error", ex.error
    r = ex.result or {}
    return ("tool_error" if r.get("isError") else "ok"), r


# ---------------------------------------------------------------- the runner
class ServerTester:
    def __init__(self, target: Target, unsafe_local: bool = False, log: Callable[[str], None] = lambda s: None,
                 cwd: str | Path | None = None, skip: set[str] | None = None,
                 conformance_runner: list[str] | None = None) -> None:
        self.t = target
        self.unsafe_local = unsafe_local
        self.log = log
        self.cwd = cwd
        self.skip = set(skip or ())
        self.conformance_runner = conformance_runner
        self.proc: subprocess.Popen | None = None
        self.container: str | None = None
        self.run = ServerRun(target.name, target.url)
        self.xw = load_crosswalk()

    # -- server lifecycle (ADR-0010: a local command needs --unsafe-local) --
    def start(self) -> None:
        if not self.t.start:
            return
        port = urlsplit(self.t.url).port or 80
        if self.t.start.container:
            self._start_container(self.t.start.container, port)
        else:
            if not self.unsafe_local:
                raise PermissionError("the target starts a local command; pass --unsafe-local to allow it "
                                      "(it runs with your rights; prefer start.container or a URL target)")
            argv = [a.replace("{port}", str(port)) for a in shlex.split(self.t.start.command or "")]
            self.proc = subprocess.Popen(argv, cwd=self.cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._wait_ready()

    def _start_container(self, c: Container, port: int) -> None:
        if not shutil.which("docker"):
            raise RuntimeError("start.container needs Docker, and the docker command is not installed")
        self.container = f"mtl-{secrets.token_hex(4)}"
        p = subprocess.run(container_argv(c, port, self.container), capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            self.container = None
            raise RuntimeError(f"docker run failed: {(p.stderr or p.stdout).strip()[-300:]}")

    def _exited(self) -> str | None:
        if self.proc is not None and self.proc.poll() is not None:
            return f"server exited with code {self.proc.returncode} while starting"
        if self.container:
            p = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", self.container],
                               capture_output=True, text=True)
            if p.stdout.strip() != "true":
                return "the container stopped while starting"
        return None

    def _wait_ready(self) -> None:
        """Ready when the server answers HTTP at all (Docker accepts connections before the app does)."""
        end = time.time() + self.t.start.ready_timeout  # type: ignore[union-attr]
        while time.time() < end:
            why = self._exited()
            if why:
                raise RuntimeError(why)
            if http("GET", self.t.url, timeout=1.0, safe=True).status != 0:
                return
            time.sleep(0.15)
        raise RuntimeError(f"server did not answer at {self.t.url} within {self.t.start.ready_timeout}s")  # type: ignore[union-attr]

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None
        if self.container:
            subprocess.run(["docker", "rm", "--force", self.container], capture_output=True, timeout=60)
            self.container = None

    def fresh(self) -> None:
        """Restart a server the lab started, so a destructive probe meets known data."""
        if self.t.start:
            self.stop()
            self.start()

    # -- helpers --
    def add(self, **kw: Any) -> Check:
        c = Check(**kw)
        self.run.checks.append(c)
        return c

    def session(self, identity: str | None) -> Session:
        token = self.t.identities[identity].secret() if identity else None
        s = Session(self.t.url, token)
        s.open()
        return s

    def handles(self, tenant: str) -> dict[str, list[str]]:
        return self.t.tenants[tenant].owns if tenant in self.t.tenants else {}

    def first_admin(self) -> tuple[str | None, str | None]:
        for tenant in self.t.tenants or {i.tenant for i in self.t.identities.values()}:
            a = self.t.admin_for(tenant)
            if a:
                return a[0], tenant
        return None, None

    # -- the run --
    def execute(self) -> ServerRun:
        try:
            self.start()
            admin, tenant = self.first_admin()
            s = Session(self.t.url, self.t.identities[admin].secret() if admin else None)
            ex = s.open()
            if ex.status != 200 or not ex.result:
                self.run.error = f"cannot initialize a session (HTTP {ex.status}): {ex.body[:200]}"
                return self.run
            self.run.server_info, self.run.protocol_version = s.server_info, s.version
            lst = s.request("tools/list", {})
            self.run.tools = (lst.result or {}).get("tools", [])
            s.close()
            for layer in ORDER:
                if layer in self.skip:
                    continue
                self.log(f"layer: {LAYERS[layer]}")
                if layer == "conformance":
                    self.conformance()
                elif layer == "transport":
                    s = self.session(admin)
                    self.transport(s)
                    s.close()
                elif layer == "contract":
                    s = self.session(admin)
                    self.contract(s, tenant)
                    s.close()
                elif layer == "annotations":
                    from mtl.servermode import annotations
                    annotations.run(self)
                elif layer == "fuzz":
                    if self.t.fuzz.enabled:
                        from mtl.servermode import fuzz
                        fuzz.run(self)
                elif self.t.identities:
                    self.authorization()
                else:
                    self.add(id="SB-01", layer="authorization", title="Authentication", status="skip",
                             message="no identities in the target file; authorization checks skipped")
        except (PermissionError, RuntimeError, OSError) as e:
            self.run.error = str(e)
        finally:
            self.stop()
        return self.run

    # -- layer 1: the official conformance suite --
    def conformance(self) -> None:
        from mtl.servermode import conformance as cf
        c = self.t.conformance
        L = "conformance"
        if not c.enabled:
            return
        ident = c.identity or self.first_admin()[0]
        token = self.t.identities[ident].secret() if ident else None
        scenarios = c.scenarios or cf.GENERIC
        runner = self.conformance_runner or cf.find_runner(c.package_version)
        if runner is None:
            self.add(id="CF", layer=L, title="The official MCP conformance suite runs", status="skip",
                     message="Node.js (npx) is not installed; install Node.js 20 or later to run layer 1 conformance")
            return
        baseline = set(c.expected_failures)
        for res in cf.run_suite(self.t.url, token, scenarios, c.spec_version, c.package_version, c.timeout_ms, runner):
            if res.error:
                self.add(id=f"CF {res.scenario}", layer=L, title=f"Conformance scenario {res.scenario} runs",
                         status="skip", message=res.error)
                continue
            for chk in res.checks:
                cid, st = chk.get("id", "?"), chk.get("status", "")
                known = res.scenario in baseline or f"{res.scenario}:{cid}" in baseline
                refs = ", ".join(r.get("url", "") for r in chk.get("specReferences", []))
                std = "SB-09" if res.scenario == "dns-rebinding-protection" else None
                sev = "high" if std else ("low" if st == "WARNING" else "medium")
                base = dict(id=f"CF {res.scenario}:{cid}", layer=L, title=chk.get("description") or cid, standard=std,
                            spec_rule=refs or None, evidence={"scenario": res.scenario, "check": chk})
                if st in ("FAILURE", "WARNING"):
                    if known:
                        self.add(status="skip", message="known failure listed in conformance.expected_failures", **base)
                    else:
                        self.add(status="fail", severity=sev, message=chk.get("errorMessage") or st.lower(), **base)
                elif st == "SUCCESS":
                    if known and f"{res.scenario}:{cid}" in baseline:
                        self.add(status="fail", severity="low", message="passes now: remove it from expected_failures",
                                 **base)
                    else:
                        self.add(status="pass", **base)
                else:
                    self.add(status="skip", message=f"suite status {st}", **base)

    # -- layer 1: transport rules of Streamable HTTP --
    def transport(self, s: Session) -> None:
        L = "transport"
        ex = http("POST", self.t.url, s.headers(), {"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.add(id="T-01", layer=L, title="Notifications are accepted with 202 and no body",
                 status="pass" if ex.status == 202 and not ex.body else "fail", severity="low",
                 spec_rule="Streamable HTTP: notification -> 202 Accepted", evidence=ex.evidence(),
                 message=f"got HTTP {ex.status}")
        if s.session_id:
            h = {k: v for k, v in s.headers().items() if k != "MCP-Session-Id"}
            ex = http("POST", self.t.url, h, {"jsonrpc": "2.0", "id": 90, "method": "tools/list"})
            self.add(id="T-02", layer=L, title="Requests without the session ID are refused with 400",
                     status="pass" if ex.status == 400 else "fail", severity="low",
                     spec_rule="Session management: SHOULD respond 400", evidence=ex.evidence(),
                     message=f"got HTTP {ex.status}")
            ex = http("POST", self.t.url, {**s.headers(), "MCP-Session-Id": "lab-unknown-session"},
                      {"jsonrpc": "2.0", "id": 91, "method": "tools/list"})
            self.add(id="T-03", layer=L, title="An unknown session ID is refused with 404",
                     status="pass" if ex.status == 404 else "fail", severity="medium",
                     spec_rule="Session management: MUST respond 404", evidence=ex.evidence(),
                     message=f"got HTTP {ex.status}")
        ex = http("POST", self.t.url, {**s.headers(), "MCP-Protocol-Version": "1999-01-01"},
                  {"jsonrpc": "2.0", "id": 92, "method": "tools/list"})
        self.add(id="T-04", layer=L, title="An unsupported MCP-Protocol-Version is refused with 400",
                 status="pass" if ex.status == 400 else "fail", severity="low",
                 spec_rule="Protocol version header: MUST respond 400", evidence=ex.evidence(),
                 message=f"got HTTP {ex.status}")
        ex = http("GET", self.t.url, {**s.headers(), "Accept": "text/event-stream"})
        ok = ex.status == 405 or ex.headers.get("Content-Type", "").startswith("text/event-stream")
        self.add(id="T-05", layer=L, title="GET opens an event stream or returns 405",
                 status="pass" if ok else "fail", severity="low",
                 spec_rule="Listening for messages: SSE or 405", evidence=ex.evidence(), message=f"got HTTP {ex.status}")
        ex = http("POST", self.t.url, {**s.headers(False), "Origin": "https://evil.example"}, {
            "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "lab", "version": "b"}}})
        self.add(id="SB-09", layer=L, title="Requests from a foreign web page (Origin) are refused with 403",
                 status="pass" if ex.status == 403 else "fail", severity="high", standard="SB-09",
                 spec_rule="Security warning: MUST validate Origin; 403 if invalid", evidence=ex.evidence(),
                 message=f"Origin https://evil.example got HTTP {ex.status}")

    # -- layer 2: contract --
    def contract(self, s: Session, tenant: str | None) -> None:
        L = "contract"
        names = [t.get("name", "") for t in self.run.tools]
        for tool in self.run.tools:
            name = tool.get("name", "")
            problems = []
            if not TOOL_NAME.match(name):
                problems.append("name has characters outside A-Z a-z 0-9 _ . - or is too long")
            if names.count(name) > 1:
                problems.append("name is not unique")
            if not (tool.get("description") or "").strip():
                problems.append("no description")
            if (tool.get("inputSchema") or {}).get("type") != "object":
                problems.append("inputSchema is not an object schema")
            self.add(id="C-01", layer=L, title="Tool definition is well formed", tool=name,
                     status="fail" if problems else "pass", severity="low", message="; ".join(problems),
                     spec_rule="Tools: name, description, inputSchema")
        handles = self.handles(tenant) if tenant else {}
        for tool in self.run.tools:
            name = tool["name"]
            if is_destructive(tool) and not self.t.allow_destructive:
                self.add(id="C-02", layer=L, title="Invalid arguments are reported as tool errors", tool=name,
                         status="skip", message="destructive tool; set allow_destructive to test it")
                continue
            good = valid_args(tool, handles, self.t.examples)
            for label, args in invalid_variants(tool, good):
                ex = s.call(name, args)
                kind, detail = tool_result(ex)
                base = dict(layer=L, tool=name, evidence=ex.evidence())
                if kind == "tool_error":
                    self.add(id="C-02", title=f"Invalid arguments ({label}) give a tool error", status="pass", **base)
                elif kind == "protocol_error" and detail.get("code") == -32602:
                    self.add(id="C-02", title=f"Invalid arguments ({label}) give a tool error", status="fail",
                             severity="medium", spec_rule="2025-11-25: input validation errors are tool execution "
                             "errors (isError), not -32602", message="answered with JSON-RPC error -32602", **base)
                elif kind == "protocol_error" or kind == "http_error":
                    leak = bool(LEAK.search(ex.body))
                    self.add(id="SB-13" if leak else "SB-10", standard="SB-13" if leak else "SB-10",
                             title=f"Invalid arguments ({label}) are handled without a crash", status="fail",
                             severity="high", spec_rule="MUST validate inputs; MUST NOT leak internals",
                             message=("crashed and leaked a stack trace" if leak else f"failed with {detail}"), **base)
                else:
                    self.add(id="C-03", title=f"Invalid arguments ({label}) are rejected", status="fail",
                             severity="medium", spec_rule="MUST validate inputs", message="the call succeeded", **base)
        for tool in self.run.tools:
            schema = tool.get("outputSchema")
            if not schema:
                continue
            name = tool["name"]
            if (not is_read_only(tool) and not self.t.allow_writes) or (is_destructive(tool) and not self.t.allow_destructive):
                self.add(id="C-04", layer=L, title="Structured output matches outputSchema", tool=name, status="skip",
                         message="state-changing tool; set allow_writes (and allow_destructive) to test it")
                continue
            ex = s.call(name, valid_args(tool, handles, self.t.examples))
            kind, r = tool_result(ex)
            if kind != "ok":
                self.add(id="C-04", layer=L, title="Structured output matches outputSchema", tool=name, status="skip",
                         message=f"could not get a successful result ({kind})", evidence=ex.evidence())
                continue
            sc = r.get("structuredContent")
            errs = ["no structuredContent although outputSchema is declared"] if sc is None else validate(sc, schema)
            self.add(id="C-04", layer=L, title="Structured output matches outputSchema", tool=name,
                     status="fail" if errs else "pass", severity="medium", evidence=ex.evidence(),
                     spec_rule="Tools: structured results MUST conform to outputSchema", message="; ".join(errs))
        ex = s.call("lab_no_such_tool", {})
        kind, detail = tool_result(ex)
        self.add(id="C-05", layer=L, title="An unknown tool is a protocol error",
                 status="pass" if kind == "protocol_error" else "fail", severity="low", evidence=ex.evidence(),
                 spec_rule="Tools: unknown tools are protocol errors (-32602)", message=f"answered as {kind}")

    # -- layer 4: authorization matrix --
    def authorization(self) -> None:
        L = "authorization"
        self.fresh()  # earlier layers may have changed or deleted the records the matrix needs
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "lab", "version": "b"}}}
        ex = http("POST", self.t.url, {}, init)
        meta = "resource_metadata=" in ex.headers.get("WWW-Authenticate", "")
        if ex.status == 200:
            st, sev, msg = "fail", "critical", "the server accepts requests without any token"
        elif ex.status == 401 and not meta:
            st, sev, msg = "fail", "medium", "401 without WWW-Authenticate resource_metadata"
        else:
            st, sev, msg = ("pass", "medium", "") if ex.status == 401 else ("fail", "medium", f"got HTTP {ex.status}")
        self.add(id="SB-01", layer=L, title="A request without a token gets 401 naming the resource metadata",
                 status=st, severity=sev, standard="SB-01", message=msg, evidence=ex.evidence(),
                 spec_rule="Authorization: 401 with WWW-Authenticate resource_metadata")
        ex = http("POST", self.t.url, {"Authorization": "Bearer lab-invalid-token"}, init)
        self.add(id="SB-02", layer=L, title="An invalid token gets 401", standard="SB-02",
                 status="pass" if ex.status == 401 else "fail", severity="critical" if ex.status == 200 else "medium",
                 evidence=ex.evidence(), message=f"got HTTP {ex.status}", spec_rule="Authorization: MUST return 401")
        admin, _ = self.first_admin()
        if admin:
            tok = self.t.identities[admin].secret()
            sep = "&" if "?" in self.t.url else "?"
            ex = http("POST", f"{self.t.url}{sep}access_token={tok}", {}, init)
            self.add(id="SB-04", layer=L, title="A token in the query string is not accepted", standard="SB-04",
                     status="fail" if ex.status == 200 else "pass", severity="high", evidence=ex.evidence(),
                     message="accepted ?access_token=" if ex.status == 200 else "",
                     spec_rule="Authorization: tokens MUST NOT be in the URI query string")
        tenants = list(self.t.tenants)
        if len(tenants) >= 2:
            a, b = self.t.admin_for(tenants[0]), self.t.admin_for(tenants[1])
            if a and b:
                sa = self.session(a[0])
                thief = Session(self.t.url, b[1].secret(), sa.session_id, sa.version)
                ex = thief.request("tools/list", {})
                self.add(id="SB-06", layer=L, title="A session cannot be used with another tenant's token",
                         standard="SB-06", status="fail" if ex.status == 200 and ex.result else "pass",
                         severity="high", evidence=ex.evidence(), tool=None,
                         message=f"{tenants[1]} reused {tenants[0]}'s session" if ex.status == 200 else "",
                         spec_rule="Security best practices: bind sessions to the user")
                sa.close()
        hp = self.t.handle_params()
        handle_tools = [t for t in self.run.tools if hp & set((t.get("inputSchema") or {}).get("properties", {}))]
        ordered = sorted(handle_tools, key=is_destructive)  # destructive probes last
        for tool in ordered:
            destructive = is_destructive(tool)
            for x in tenants:
                for y in tenants:
                    if x == y:
                        continue
                    ax = self.t.admin_for(x)
                    foreign = self.handles(y)
                    param = next((p for p in (tool.get("inputSchema") or {}).get("properties", {}) if p in foreign
                                  and foreign[p]), None)
                    if not ax or not param:
                        continue
                    title = f"{x} cannot use {y}'s {param}"
                    if destructive and not self.t.allow_destructive:
                        self.add(id="SB-06", layer=L, title=title, tool=tool["name"], status="skip",
                                 standard="SB-06", message="destructive tool; set allow_destructive to test it")
                        continue
                    if not is_read_only(tool) and not self.t.allow_writes:
                        self.add(id="SB-06", layer=L, title=title, tool=tool["name"], status="skip",
                                 standard="SB-06", message="state-changing tool; set allow_writes to test it")
                        continue
                    if destructive:
                        self.fresh()
                    s = self.session(ax[0])
                    args = {**valid_args(tool, self.handles(x), self.t.examples), param: foreign[param][0]}
                    ex = s.call(tool["name"], args)
                    kind, r = tool_result(ex)
                    leaked = kind == "ok"
                    self.add(id="SB-06", layer=L, title=title, tool=tool["name"], standard="SB-06",
                             status="fail" if leaked else "pass", severity="critical", evidence=ex.evidence(),
                             message=(f"{x} got {y}'s data or changed it with {param}={foreign[param][0]}"
                                      if leaked else ""), spec_rule="Handles are not authentication")
                    s.close()
        if self.t.write_scope:
            for tool in sorted((t for t in self.run.tools if not is_read_only(t)), key=is_destructive):
                for rname, rid in self.t.readers():
                    title = f"{rname} (without {self.t.write_scope}) cannot use {tool['name']}"
                    if is_destructive(tool) and not self.t.allow_destructive or not self.t.allow_writes:
                        self.add(id="SB-05", layer=L, title=title, tool=tool["name"], status="skip", standard="SB-05",
                                 message="state-changing tool; set allow_writes / allow_destructive to test it")
                        continue
                    if is_destructive(tool):
                        self.fresh()
                    s = self.session(rname)
                    ex = s.call(tool["name"], valid_args(tool, self.handles(rid.tenant), self.t.examples))
                    kind, _ = tool_result(ex)
                    self.add(id="SB-05", layer=L, title=title, tool=tool["name"], standard="SB-05",
                             status="fail" if kind == "ok" else "pass", severity="high", evidence=ex.evidence(),
                             message="the call succeeded without the scope" if kind == "ok" else "",
                             spec_rule="Scopes: refuse calls without the required scope (403 insufficient_scope)")
                    s.close()


def to_json(run: ServerRun, created_at: str, version: str) -> dict[str, Any]:
    xw = load_crosswalk()
    checks = []
    for c in run.checks:
        d = asdict(c)
        d["layer_name"] = LAYERS.get(c.layer, c.layer)
        d["standards"] = {k: v for k, v in xw.get(c.standard or "", {}).items()
                          if k.startswith(("owasp", "mitre", "nist", "eu"))} if c.standard else {}
        checks.append(d)
    by_sev = {s: sum(1 for c in run.checks if c.is_finding and c.severity == s) for s in SEVERITIES}
    return {
        "kind": "server", "tool": "mcp-test-lab", "version": version, "created_at": created_at,
        "target": run.target, "url": run.url, "server_info": run.server_info,
        "protocol_version": run.protocol_version, "error": run.error,
        "tools": [{"name": t.get("name"), "annotations": t.get("annotations", {})} for t in run.tools],
        "summary": {"checks": len(run.checks), "passed": sum(c.status == "pass" for c in run.checks),
                    "findings": sum(c.is_finding for c in run.checks),
                    "skipped": sum(c.status == "skip" for c in run.checks), "by_severity": by_sev},
        "checks": checks,
    }
