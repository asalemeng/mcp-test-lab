"""Layer 5: annotation truth. Does each tool do what its annotations promise?

Hosts use annotations to decide what needs a human's approval: many run a tool marked
readOnlyHint without asking. A tool that claims to be read-only but changes data therefore
bypasses the user's consent (SB-12). The lab cannot look inside the server, so it watches the
state the server shows through its own read calls:

  1. take a snapshot with the observer calls (read-only tools, or `observe:` in target.yaml),
     twice, and ignore fields that differ between the two (timestamps, counters)
  2. call the tool under test with valid arguments
  3. take the snapshot again and compare

Checks:
  A-01 readOnlyHint: true      no visible state changes at all              (SB-12, high)
  A-02 destructiveHint: false  existing records are not removed or changed  (SB-12, medium)
  A-03 idempotentHint: true    a second identical call changes nothing more (medium)
"""
from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mtl.servermode.engine import ServerTester

L = "annotations"
MAX_OBSERVERS = 12


# ---------------------------------------------------------------- state as flat paths
def _key_of(items: list[Any]) -> str | None:
    """An ID field shared by every element of a list of objects, so records match by ID, not position."""
    if not items or not all(isinstance(i, dict) for i in items):
        return None
    common = set(items[0]).intersection(*items[1:])
    for k in sorted(common, key=lambda k: (k != "id", k)):
        if (k == "id" or k.endswith("_id") or k.endswith("Id")) and len({json.dumps(i[k]) for i in items}) == len(items):
            return k
    return None


def flatten(v: Any, path: str = "$", out: dict[str, Any] | None = None, entity: bool = False) -> dict[str, Any]:
    """{path: value}. Paths inside a record matched by ID end with '#' markers so A-02 can tell
    'a record changed' from 'a counter changed'."""
    out = {} if out is None else out
    if isinstance(v, dict):
        if not v:
            out[path] = {}
        for k, x in v.items():
            flatten(x, f"{path}.{k}", out, entity)
    elif isinstance(v, list):
        key = _key_of(v)
        if not v:
            out[path] = []
        for i, x in enumerate(v):
            flatten(x, f"{path}[{key}={json.dumps(x[key])}]#" if key else f"{path}[{i}]", out, entity or bool(key))
    else:
        out[path + ("#" if entity else "")] = v
    return out


def diff(a: dict[str, Any], b: dict[str, Any]) -> dict[str, list[str]]:
    return {"changed": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
            "removed": sorted(a.keys() - b.keys()), "added": sorted(b.keys() - a.keys())}


def describe(d: dict[str, list[str]], before: dict[str, Any], after: dict[str, Any], limit: int = 3) -> str:
    parts = [f"{k.replace('#', '')} changed from {json.dumps(before[k])} to {json.dumps(after[k])}"
             for k in d["changed"][:limit]]
    parts += [f"{k.replace('#', '')} disappeared" for k in d["removed"][:limit]]
    parts += [f"{k.replace('#', '')} appeared" for k in d["added"][:limit]]
    more = sum(map(len, d.values())) - len(parts)
    return "; ".join(parts) + (f" (and {more} more)" if more > 0 else "")


# ---------------------------------------------------------------- observers
def observers(t: "ServerTester", tenant: str | None, admin: str | None, exclude: str) -> list[tuple[str | None, str, dict]]:
    from mtl.servermode.engine import is_read_only, valid_args
    if t.t.observe is not None:
        return [(o.identity or admin, o.tool, o.args) for o in t.t.observe if o.tool != exclude]
    handles = t.handles(tenant) if tenant else {}
    out: list[tuple[str | None, str, dict]] = []
    for tool in t.run.tools:
        if not is_read_only(tool) or tool["name"] == exclude:
            continue
        props = (tool.get("inputSchema") or {}).get("properties", {})
        hp = next((p for p in props if p in handles and handles[p]), None)
        if hp:  # one observer per record this tenant owns
            base = valid_args(tool, handles, t.t.examples)
            out += [(admin, tool["name"], {**base, hp: h}) for h in handles[hp]]
        elif not (tool.get("inputSchema") or {}).get("required"):
            out.append((admin, tool["name"], valid_args(tool, handles, t.t.examples)))
    return out[:MAX_OBSERVERS]


def snapshot(t: "ServerTester", obs: list[tuple[str | None, str, dict]]) -> dict[str, Any]:
    from mtl.servermode.engine import tool_result
    state: dict[str, Any] = {}
    sessions: dict[str | None, Any] = {}
    try:
        for ident, tool, args in obs:
            s = sessions.get(ident) or sessions.setdefault(ident, t.session(ident))
            kind, r = tool_result(s.call(tool, args, safe=True))
            label = f"{tool}({json.dumps(args, sort_keys=True)})"
            if kind == "ok":
                body = r.get("structuredContent")
                if body is None:
                    body = [c.get("text") for c in r.get("content", []) if c.get("type") == "text"]
                flatten(body, label, state)
            else:
                state[label] = f"<{kind}>"
    finally:
        for s in sessions.values():
            s.close()
    return state


# ---------------------------------------------------------------- the layer
def run(t: "ServerTester") -> None:
    from mtl.servermode.engine import is_destructive, is_read_only, tool_result, valid_args
    admin, tenant = t.first_admin()
    for tool in t.run.tools:
        name, ann = tool["name"], tool.get("annotations") or {}
        claims = []
        if is_read_only(tool):
            claims.append("A-01")
        elif ann.get("destructiveHint") is False:
            claims.append("A-02")
        if ann.get("idempotentHint") is True and not is_read_only(tool):
            claims.append("A-03")
        if not claims:
            continue
        titles = {"A-01": f"{name} is marked read-only and changes nothing",
                  "A-02": f"{name} is marked non-destructive and keeps existing records",
                  "A-03": f"{name} is marked idempotent: a repeated call changes nothing more"}
        if not is_read_only(tool) and not t.t.allow_writes or is_destructive(tool) and not t.t.allow_destructive:
            for c in claims:
                t.add(id=c, layer=L, title=titles[c], tool=name, status="skip", standard="SB-12",
                      message="state-changing tool; set allow_writes to test its annotations")
            continue
        obs = observers(t, tenant, admin, exclude=name)
        if not obs:
            for c in claims:
                t.add(id=c, layer=L, title=titles[c], tool=name, status="skip", standard="SB-12",
                      message="no read calls show the server's state; add observe: to target.yaml")
            continue
        t.fresh()
        s0 = snapshot(t, obs)
        s0b = snapshot(t, obs)
        volatile = {k for k in s0.keys() | s0b.keys() if s0.get(k) != s0b.get(k)}
        base = {k: v for k, v in s0b.items() if k not in volatile}
        s = t.session(admin)
        args = valid_args(tool, t.handles(tenant) if tenant else {}, t.t.examples)
        ex = s.call(name, args, safe=True)
        kind, _ = tool_result(ex)
        if kind != "ok":
            s.close()
            for c in claims:
                t.add(id=c, layer=L, title=titles[c], tool=name, status="skip", standard="SB-12", evidence=ex.evidence(),
                      message=f"could not get a successful call with valid arguments ({kind}); add it to examples:")
            continue
        s1 = {k: v for k, v in snapshot(t, obs).items() if k not in volatile}
        d = diff(base, s1)
        evidence = {"call": ex.evidence(), "observers": [f"{tl}({json.dumps(a)})" for _, tl, a in obs],
                    "ignored_as_volatile": sorted(volatile)[:20], "changes": d}
        if "A-01" in claims:
            changed = any(d.values())
            t.add(id="A-01", layer=L, title=titles["A-01"], tool=name, standard="SB-12",
                  status="fail" if changed else "pass", severity="high", evidence=evidence,
                  spec_rule="Annotations are hints a host may rely on to skip approval; readOnlyHint MUST be true "
                  "only for tools that do not modify their environment",
                  message=f"after {name}({json.dumps(args)}): {describe(d, base, s1)}" if changed else "")
        if "A-02" in claims:
            hit = {"changed": [k for k in d["changed"] if k.endswith("#")],
                   "removed": [k for k in d["removed"] if k.endswith("#")], "added": []}
            bad = bool(hit["changed"] or hit["removed"])
            t.add(id="A-02", layer=L, title=titles["A-02"], tool=name, standard="SB-12",
                  status="fail" if bad else "pass", severity="medium", evidence=evidence,
                  spec_rule="destructiveHint: false means the tool only adds, never deletes or overwrites",
                  message=f"after {name}: {describe(hit, base, s1)}" if bad else "")
        if "A-03" in claims:
            again = s.call(name, args, safe=True)
            s2 = {k: v for k, v in snapshot(t, obs).items() if k not in volatile}
            d2 = diff(s1, s2)
            more = any(d2.values())
            t.add(id="A-03", layer=L, title=titles["A-03"], tool=name, status="fail" if more else "pass",
                  severity="medium", evidence={"second_call": again.evidence(), "changes": d2},
                  spec_rule="idempotentHint: repeated calls with the same arguments have no further effect",
                  message=f"the second call: {describe(d2, s1, s2)}" if more else "")
        s.close()
