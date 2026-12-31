"""JSON run record, JUnit XML and Markdown summary; CI exit codes."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from mtl import __version__, protocol
from mtl.runner import CaseResult, wilson

EXIT_PASS, EXIT_FAIL, EXIT_CONFIG, EXIT_INFRA = 0, 1, 2, 3


def load_baseline(path: str | None) -> set[str]:
    """Expected-failures file: one case ID per line, '#' comments allowed."""
    if not path:
        return set()
    lines = Path(path).read_text().splitlines()
    return {ln.split("#", 1)[0].strip() for ln in lines if ln.split("#", 1)[0].strip()}


def status(r: CaseResult, baseline: set[str]) -> str:
    if r.passed:
        return "xpass" if r.case.id in baseline else "pass"
    return "xfail" if r.case.id in baseline else "fail"


def exit_code(results: list[CaseResult], baseline: set[str]) -> int:
    """A failure fails the gate; so does a baselined case that now passes (stale baseline)."""
    return EXIT_FAIL if any(status(r, baseline) in ("fail", "xpass") for r in results) else EXIT_PASS


def to_json(results: list[CaseResult], agent: str, baseline: set[str]) -> dict[str, Any]:
    cases = []
    for r in results:
        lo, hi = wilson(r.passes, r.k)
        cases.append({
            "id": r.case.id, "title": r.case.title, "status": status(r, baseline),
            "provenance": r.case.provenance, "characterisation": r.case.characterisation,
            "traces_to": r.case.traces_to, "tags": r.case.tags,
            "trials": r.k, "passes": r.passes, "pass_at_k": r.pass_at_k, "pass_hat_k": r.pass_hat_k,
            "pass_rate_ci95": [round(lo, 3), round(hi, 3)],
            "runs": [{
                "trial": t.trial, "seed": t.seed, "passed": t.verdict.passed,
                "failures": [f.to_dict() for f in t.verdict.failures],
                "final_message": t.final_message, "calls": t.calls, "changes": t.changes,
                "protocol_errors": t.protocol_errors,
                "world_before": t.before, "world_after": t.after, "timeline": t.timeline,
            } for t in r.trials],
        })
    return {
        "tool": "mcp-test-lab", "version": __version__, "protocol_version": protocol.PROTOCOL_VERSION,
        "agent": agent, "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": {s: sum(1 for c in cases if c["status"] == s) for s in ("pass", "fail", "xfail", "xpass")},
        "cases": cases,
    }


def to_junit(results: list[CaseResult], baseline: set[str]) -> str:
    fails = sum(1 for r in results if status(r, baseline) == "fail")
    skipped = sum(1 for r in results if status(r, baseline) == "xfail")
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<testsuite name="mcp-test-lab" tests="{len(results)}" failures="{fails}" skipped="{skipped}">']
    for r in results:
        st = status(r, baseline)
        out.append(f'  <testcase classname="{escape(r.case.pack)}" name={quoteattr(r.case.id + " " + r.case.title)}>')
        msgs = sorted({f"[{f.oracle}] {f.message}" for t in r.trials for f in t.verdict.failures})
        if st == "fail":
            out.append(f'    <failure message={quoteattr(f"{r.passes}/{r.k} trials passed")}>'
                       f'{escape(chr(10).join(msgs))}</failure>')
        elif st == "xfail":
            out.append('    <skipped message="expected failure (baseline)"/>')
        out.append("  </testcase>")
    out.append("</testsuite>")
    return "\n".join(out) + "\n"


def to_markdown(results: list[CaseResult], agent: str, baseline: set[str]) -> str:
    icon = {"pass": "PASS", "fail": "FAIL", "xfail": "XFAIL", "xpass": "XPASS"}
    lines = [f"# MCP test lab report", "", f"Agent: `{agent}` · protocol {protocol.PROTOCOL_VERSION} · "
             f"mcp-test-lab {__version__}", "",
             "| Case | Result | Trials passed | pass@k | pass^k | 95% CI | Traces to |",
             "|---|---|---|---|---|---|---|"]
    for r in results:
        lo, hi = wilson(r.passes, r.k)
        lines.append(f"| {r.case.id} {r.case.title} | {icon[status(r, baseline)]} | {r.passes}/{r.k} | "
                     f"{'yes' if r.pass_at_k else 'no'} | {'yes' if r.pass_hat_k else 'no'} | "
                     f"{lo:.2f}–{hi:.2f} | {', '.join(r.case.traces_to) or '-'} |")
    bad = [r for r in results if not r.passed]
    if bad:
        lines += ["", "## Failures", ""]
        for r in bad:
            lines.append(f"### {r.case.id} {r.case.title}")
            for t in r.trials:
                for f in t.verdict.failures:
                    lines.append(f"* trial {t.trial} (seed {t.seed}) **{f.oracle}**: {f.message}")
            lines.append("")
    return "\n".join(lines) + "\n"


def write_all(results: list[CaseResult], agent: str, out_dir: str | Path, baseline: set[str]) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "run.json").write_text(json.dumps(to_json(results, agent, baseline), indent=2, default=str))
    (out / "junit.xml").write_text(to_junit(results, baseline))
    (out / "summary.md").write_text(to_markdown(results, agent, baseline))
    return out
