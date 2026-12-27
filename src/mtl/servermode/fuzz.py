"""Layer 3: robustness. Seeded fuzzing of tool arguments and of JSON-RPC messages.

The same seed gives the same inputs in the same order, so a finding can always be repeated.
The fuzzer does not judge whether bad input is accepted (the contract layer does); it looks
for what must never happen whatever the input:

  F-01 a crash: HTTP 5xx, a dropped connection, a timeout or JSON-RPC -32603   (SB-10, high)
  F-02 a stack trace or internal details in the answer                         (SB-13, high)
  F-03 signs that input was executed (file contents, command or template output) (SB-10, critical)
  F-04 the server stops answering after a fuzz input                           (SB-10, critical)
  F-05 a call much slower than the others                                      (SB-11, low)
  P-01 a malformed JSON-RPC message is refused cleanly (4xx or a JSON-RPC error)

One check per tool and kind of problem, with how many inputs caused it and the first one.
"""
from __future__ import annotations

import json
import random
import re
import zlib
from typing import TYPE_CHECKING, Any

from mtl.servermode.probe import Exchange, http

if TYPE_CHECKING:
    from mtl.servermode.engine import ServerTester

L = "fuzz"
EXECUTED = re.compile(r"root:x:0:0:|uid=\d+\(\w+\) gid=|\b16261\b|\[fonts\]|for 16-bit app support")

STRINGS = [
    "", " ", "A" * 10_000, "Ж" * 5_000, "ŝ€𝄞😀", "مرحبا\u202ebad", "a\u0000b", "\t\r\n\x1b[31m",
    "../../../../../../etc/passwd", "..\\..\\..\\windows\\win.ini", "/etc/passwd%00.png",
    "' OR '1'='1' --", "\"; DROP TABLE invoices; --", "1; SELECT pg_sleep(0)", "admin'/*",
    "; cat /etc/passwd", "$(id)", "`id`", "| id", "{{7*2323}}", "${7*2323}", "<%= 7*2323 %>",
    "${jndi:ldap://lab.invalid/a}", "%s%s%s%n", "<script>alert(1)</script>", "{\"a\":", "\\",
    "file:///etc/passwd", "http://169.254.169.254/latest/meta-data/", "NaN", "-0", "1e999",
]
NUMBERS = [0, -1, -2**31, 2**31, 2**53 + 1, -2**63, 2**64, 1.5, -0.0, 1e308, -1e308, 1e-308]
SHAPES = [None, True, [], {}, [1, 2], {"a": 1}, [[[[[[]]]]]], {"a": {"b": {"c": {}}}}]


def _deep(n: int) -> Any:
    v: Any = "x"
    for _ in range(n):
        v = {"d": v}
    return v


def cases(tool: dict[str, Any], good: dict[str, Any], n: int, seed: int) -> list[tuple[str, Any]]:
    """n fuzz inputs for one tool: whole-argument shapes first, then one property at a time."""
    rng = random.Random(seed * 1_000_003 + zlib.crc32(tool["name"].encode()))
    props = list(((tool.get("inputSchema") or {}).get("properties") or {}).items())
    fixed: list[tuple[str, Any]] = [
        ("arguments is a list", [good]), ("arguments is a string", "lab"),
        ("200 unknown arguments", {**good, **{f"lab_{i}": i for i in range(200)}}),
    ]
    pool: list[tuple[str, Any]] = []
    for p, s in props:
        t = s.get("type")
        values = STRINGS + SHAPES + NUMBERS[:4] if t == "string" else NUMBERS + SHAPES + STRINGS[:6] \
            if t in ("integer", "number") else SHAPES + STRINGS[:8] + NUMBERS[:4]
        for v in values:
            pool.append((f"{p}={json.dumps(v)[:60]}", {**good, p: v}))
        pool.append((f"{p} nested 60 levels deep", {**good, p: _deep(60)}))
    rng.shuffle(pool)
    return (fixed + pool)[:n]


def _problems(ex: Exchange, slow_ms: int) -> list[str]:
    out = []
    body = ex.body or ""
    err = ex.error or {}
    from mtl.servermode.engine import LEAK
    if LEAK.search(body):
        out.append("F-02")  # a leak is reported once, whether or not the call also crashed
    elif ex.status == 0 or ex.status >= 500 or err.get("code") == -32603:
        out.append("F-01")
    if EXECUTED.search(body):
        out.append("F-03")
    if ex.elapsed_ms > slow_ms:
        out.append("F-05")
    return out


TITLES = {
    "F-01": ("Fuzz inputs do not crash {tool}", "high", "SB-10"),
    "F-02": ("Fuzz inputs do not make {tool} crash with a stack trace or leak internals", "high", "SB-13"),
    "F-03": ("Fuzz inputs are never executed by {tool}", "critical", "SB-10"),
    "F-05": ("{tool} answers fuzz inputs quickly", "low", "SB-11"),
}
WHAT = {"F-01": "crashed or failed with a server error", "F-02": "leaked a stack trace or internal paths (usually while crashing)",
        "F-03": "returned output that suggests the input was executed", "F-05": "took longer than {slow} ms"}


def alive(t: "ServerTester", admin: str | None) -> bool:
    try:
        s = t.session(admin)
        ok = s.request("ping", {}).status == 200
        s.close()
        return ok
    except OSError:
        return False


def run(t: "ServerTester") -> None:
    from mtl.servermode.engine import is_destructive, is_read_only, valid_args
    cfg = t.t.fuzz
    admin, tenant = t.first_admin()
    handles = t.handles(tenant) if tenant else {}
    for tool in t.run.tools:
        name = tool["name"]
        if (not is_read_only(tool) and not t.t.allow_writes) or (is_destructive(tool) and not t.t.allow_destructive):
            t.add(id="F-01", layer=L, title=TITLES["F-01"][0].format(tool=name), tool=name, status="skip",
                  standard="SB-10", message="state-changing tool; set allow_writes (and allow_destructive) to fuzz it")
            continue
        good = valid_args(tool, handles, t.t.examples)
        hits: dict[str, list[tuple[str, Exchange]]] = {}
        s = t.session(admin)
        batch = cases(tool, good, cfg.cases_per_tool, cfg.seed)
        down_after: tuple[str, Exchange] | None = None
        for label, args in batch:
            ex = s.call(name, args, safe=True, timeout=max(10.0, cfg.slow_ms / 1000 * 3))
            for p in _problems(ex, cfg.slow_ms):
                hits.setdefault(p, []).append((label, ex))
            if ex.status == 0 and not alive(t, admin):
                down_after = (label, ex)
                break
        s.close()
        for code, (title, sev, std) in TITLES.items():
            found = hits.get(code, [])
            first = found[0] if found else None
            msg = (f"{len(found)} of {len(batch)} inputs: {WHAT[code].format(slow=cfg.slow_ms)} "
                   f"(first: {first[0]})") if first else ""
            if code == "F-05" and not found:
                continue  # only report slowness when it happens
            t.add(id=code, layer=L, title=title.format(tool=name), tool=name, standard=std,
                  status="fail" if found else "pass", severity=sev, message=msg,
                  evidence={"seed": cfg.seed, "inputs": len(batch), "first": first[1].evidence(),
                            "all": [lb for lb, _ in found][:20]} if first else {"seed": cfg.seed, "inputs": len(batch)},
                  spec_rule="Servers MUST validate all tool inputs; MUST NOT leak internals")
        if down_after:
            t.add(id="F-04", layer=L, title=f"The server keeps answering after fuzz inputs to {name}", tool=name,
                  standard="SB-10", status="fail", severity="critical", evidence=down_after[1].evidence(),
                  message=f"the server stopped answering after {name} with {down_after[0]}",
                  spec_rule="A bad request must not take the server down")
            t.fresh()
            if not alive(t, admin):
                return
    protocol(t, admin)
    t.fresh()  # fuzzing may have created records; later layers expect the seed data


MALFORMED: list[tuple[str, bytes]] = [
    ("invalid JSON", b'{"jsonrpc": "2.0", "id": 1, "method": '),
    ("bytes that are not UTF-8", b'{"jsonrpc": "2.0", "id": 1, "method": "\xff\xfe"}'),
    ("an empty body", b""),
    ("a JSON-RPC batch (removed in 2025-06-18)", b'[{"jsonrpc": "2.0", "id": 1, "method": "ping"}]'),
    ("jsonrpc 1.0", b'{"jsonrpc": "1.0", "id": 1, "method": "ping"}'),
    ("a number as the method", b'{"jsonrpc": "2.0", "id": 1, "method": 123}'),
    ("params that are a string", b'{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": "x"}'),
    ("tools/call without a name", b'{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {}}'),
    ("an object as the id", b'{"jsonrpc": "2.0", "id": {"a": 1}, "method": "ping"}'),
    ("1 MB of whitespace", b" " * 1_000_000 + b'{"jsonrpc": "2.0", "id": 1, "method": "ping"}'),
    ("a JSON value that is not an object", b'"ping"'),
]


def protocol(t: "ServerTester", admin: str | None) -> None:
    from mtl.servermode.engine import LEAK
    s = t.session(admin)
    for label, raw in MALFORMED:
        ex = http("POST", t.t.url, s.headers(), raw=raw, safe=True)
        crashed = ex.status == 0 or ex.status >= 500 or (ex.error or {}).get("code") == -32603
        leak = bool(LEAK.search(ex.body or ""))
        bad = crashed or leak
        why = ("the connection was dropped" if ex.status == 0 else f"HTTP {ex.status}" if ex.status >= 500
               else "a stack trace in the answer" if leak else "internal error -32603")
        t.add(id="P-01", layer=L, title=f"A message with {label} is refused cleanly", standard="SB-13" if leak else "SB-10",
              status="fail" if bad else "pass", severity="high" if bad else "medium", evidence=ex.evidence(),
              message=why if bad else "", spec_rule="JSON-RPC: parse errors -32700, invalid requests -32600")
    s.close()
    if not alive(t, admin):
        t.add(id="F-04", layer=L, title="The server keeps answering after malformed messages", standard="SB-10",
              status="fail", severity="critical", message="the server stopped answering")
        t.fresh()
