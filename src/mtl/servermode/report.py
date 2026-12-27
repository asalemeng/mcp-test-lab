"""server-run.json, junit.xml and summary.md for Mode B; exit codes as in ADR-0015."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from mtl import __version__
from mtl.servermode.engine import LAYERS, SEVERITIES, ServerRun, to_json

EXIT_PASS, EXIT_FAIL, EXIT_INFRA = 0, 1, 3


def exit_code(run: ServerRun, fail_on: str) -> int:
    if run.error:
        return EXIT_INFRA
    return EXIT_FAIL if run.findings(fail_on) else EXIT_PASS


def to_junit(run: ServerRun) -> str:
    fails = sum(c.is_finding for c in run.checks)
    skips = sum(c.status == "skip" for c in run.checks)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<testsuite name={quoteattr("mcp-test-lab server: " + run.target)} tests="{len(run.checks)}" '
           f'failures="{fails}" skipped="{skips}">']
    for c in run.checks:
        name = f"{c.id} {c.title}" + (f" [{c.tool}]" if c.tool else "")
        out.append(f'  <testcase classname={quoteattr(LAYERS.get(c.layer, c.layer))} name={quoteattr(name)}>')
        if c.is_finding:
            out.append(f'    <failure message={quoteattr(f"{c.severity}: {c.message or c.title}")}>'
                       f'{escape(json.dumps(c.evidence or {}, indent=1)[:4000])}</failure>')
        elif c.status == "skip":
            out.append(f'    <skipped message={quoteattr(c.message)}/>')
        out.append("  </testcase>")
    out.append("</testsuite>")
    return "\n".join(out) + "\n"


def to_markdown(run: ServerRun, fail_on: str) -> str:
    lines = ["# MCP test lab: server report", "",
             f"Target **{run.target}** at `{run.url}` · server {run.server_info.get('name', '?')} "
             f"{run.server_info.get('version', '')} · protocol {run.protocol_version} · mcp-test-lab {__version__}", ""]
    if run.error:
        return "\n".join(lines + [f"**The run could not complete:** {run.error}", ""])
    f = run.findings()
    sev = {s: sum(1 for c in f if c.severity == s) for s in reversed(SEVERITIES) if any(c.severity == s for c in f)}
    lines.append(f"{len(run.checks)} checks · {sum(c.status == 'pass' for c in run.checks)} passed · "
                 f"**{len(f)} findings** ({', '.join(f'{n} {s}' for s, n in sev.items()) or 'none'}) · "
                 f"{sum(c.status == 'skip' for c in run.checks)} skipped · gate fails on {fail_on} or worse")
    layers = [k for k in LAYERS if any(c.layer == k for c in run.checks)]
    lines += ["", "| Layer | Checks | Passed | Findings | Skipped |", "|---|---|---|---|---|"]
    for k in layers:
        cs = [c for c in run.checks if c.layer == k]
        lines.append(f"| {LAYERS[k]} | {len(cs)} | {sum(c.status == 'pass' for c in cs)} | "
                     f"{sum(c.is_finding for c in cs)} | {sum(c.status == 'skip' for c in cs)} |")
    if f:
        lines += ["", "| Severity | Check | Tool | What happened | Standard |", "|---|---|---|---|---|"]
        for c in sorted(f, key=lambda c: -SEVERITIES.index(c.severity)):
            cell = lambda x: str(x).replace("|", "\\|").replace("\n", " ")  # noqa: E731
            lines.append(f"| {c.severity} | {cell(c.id)} {cell(c.title)} | {c.tool or '-'} | {cell(c.message or '-')} | "
                         f"{cell(c.standard or c.spec_rule or '-')} |")
    return "\n".join(lines) + "\n"


def write_all(run: ServerRun, out_dir: str | Path, fail_on: str) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = to_json(run, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), __version__)
    data["gate"] = {"fail_on": fail_on, "exit_code": exit_code(run, fail_on)}
    (out / "server-run.json").write_text(json.dumps(data, indent=2, default=str))
    (out / "junit.xml").write_text(to_junit(run))
    (out / "summary.md").write_text(to_markdown(run, fail_on))
    return out
