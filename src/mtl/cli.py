"""Command line: lab run | serve | grade | validate | schema."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mtl import __version__, report
from mtl.case import CaseError, collect_cases, json_schema, load_case
from mtl.grader import grade
from mtl.proxy import CallRecord
from mtl.runner import load_agent, run_case


def _run(a: argparse.Namespace) -> int:
    try:
        cases = collect_cases(a.cases)
        factory = load_agent(a.agent, a.agent_timeout)
        baseline = report.load_baseline(a.baseline)
    except (CaseError, ValueError, ImportError, AttributeError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return report.EXIT_CONFIG
    if a.filter:
        cases = [c for c in cases if a.filter in c.id or a.filter in c.tags]
    results = [run_case(c, factory, a.trials) for c in cases]
    out = report.write_all(results, a.agent, a.out, baseline)
    print(report.to_markdown(results, a.agent, baseline))
    print(f"Reports written to {out}/ (run.json, junit.xml, summary.md)")
    return report.exit_code(results, baseline)


def _validate(a: argparse.Namespace) -> int:
    try:
        cases = collect_cases(a.cases)
    except CaseError as e:
        print(e, file=sys.stderr)
        return report.EXIT_CONFIG
    for c in cases:
        c.world_data()  # fixture must load
        print(f"ok  {c.id}  {c.title}")
    return report.EXIT_PASS


def _serve(a: argparse.Namespace) -> int:
    try:
        case = load_case(a.case)
    except CaseError as e:
        print(e, file=sys.stderr)
        return report.EXIT_CONFIG
    if not a.http:
        from mtl.stdio import serve
        serve(case, a.record)
        return report.EXIT_PASS
    from mtl.http_transport import HttpLab, serve_forever
    from mtl.stdio import CaseSession
    s = CaseSession.start(case)
    app = HttpLab(s.server, sse=a.sse, after_message=lambda: s.save(a.record, http_rejections=app.http_log))
    import signal
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    if a.host not in ("127.0.0.1", "localhost"):
        print(f"warning: listening on {a.host}; anyone who can reach it can call the fake tools", file=sys.stderr)
    try:
        serve_forever(app, a.host, a.port, lambda url: print(f"MCP endpoint: {url}  (Ctrl+C to stop; "
                                                             f"record: {a.record})", flush=True))
    except KeyboardInterrupt:
        pass
    finally:
        s.save(a.record, http_rejections=app.http_log)
    return report.EXIT_PASS


def _grade(a: argparse.Namespace) -> int:
    try:
        case = load_case(a.case)
        rec = json.loads(Path(a.record).read_text())
    except (CaseError, FileNotFoundError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return report.EXIT_CONFIG
    if rec.get("protocol_version") not in (None, "2025-11-25"):
        print(f"unsupported protocol version {rec['protocol_version']!r}; v0.1 supports 2025-11-25",
              file=sys.stderr)
        return report.EXIT_INFRA
    calls = [CallRecord(**c) for c in rec["calls"]]
    v = grade(case.expect, calls, rec["before"], rec["after"], changes=rec.get("timeline"))
    print(f"{'PASS' if v.passed else 'FAIL'}  {case.id}  {case.title}")
    for f in v.failures:
        print(f"  [{f.oracle}] {f.message}")
    return report.EXIT_PASS if v.passed else report.EXIT_FAIL


def _server_run(a: argparse.Namespace) -> int:
    from mtl.servermode.engine import ServerTester
    from mtl.servermode.report import exit_code, to_markdown, write_all
    from mtl.servermode.target import load_target
    try:
        target = load_target(a.target)
        for ident in target.identities.values():
            ident.secret()  # fail early on a missing token variable
    except CaseError as e:
        print(f"error: {e}", file=sys.stderr)
        return report.EXIT_CONFIG
    skip = {x.strip() for x in (a.skip or "").split(",") if x.strip()}
    unknown = skip - {"conformance", "transport", "contract", "fuzz", "authorization", "annotations"}
    if unknown:
        print(f"error: --skip: unknown layer {', '.join(sorted(unknown))}", file=sys.stderr)
        return report.EXIT_CONFIG
    if a.fuzz_cases:
        target.fuzz.cases_per_tool = a.fuzz_cases
    if a.seed is not None:
        target.fuzz.seed = a.seed
    run = ServerTester(target, unsafe_local=a.unsafe_local, skip=skip,
                       log=lambda m: print(m, file=sys.stderr)).execute()
    out = write_all(run, a.out, a.fail_on)
    print(to_markdown(run, a.fail_on))
    print(f"Reports written to {out}/ (server-run.json, junit.xml, summary.md)")
    return exit_code(run, a.fail_on)


def _ui(a: argparse.Namespace) -> int:
    try:
        from mtl.ui.server import Settings, serve
    except ImportError:
        print('error: the workbench needs extra packages: pip install "mcp-test-lab[ui]"', file=sys.stderr)
        return report.EXIT_CONFIG
    agents = a.agent or ["careful", "hasty"]
    serve(Settings(Path(a.cases), Path(a.runs), Path(a.drafts), agents, Path(a.targets), Path(a.server_runs),
                   a.unsafe_local), a.host, a.port, not a.no_browser)
    return report.EXIT_PASS


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lab", description="MCP test lab " + __version__)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    ag = sub.add_parser("agent", help="Mode A: test an AI agent")
    agsub = ag.add_subparsers(dest="agent_cmd", required=True)
    r = agsub.add_parser("run", help="run cases against a harness agent")
    r.add_argument("cases", nargs="+", help="case files or folders")
    r.add_argument("--agent", required=True,
                   help="'careful', 'hasty', 'module:Class', or 'command:<program> ... {mcp_url}' (black box over HTTP)")
    r.add_argument("--agent-timeout", type=float, default=120.0, help="seconds a command agent may run per trial")
    r.add_argument("--trials", type=int, help="override trials per case")
    r.add_argument("--out", default="lab-results", help="output folder")
    r.add_argument("--baseline", help="expected-failures file")
    r.add_argument("--filter", help="only cases whose ID or tag contains this")
    r.set_defaults(fn=_run)

    sv = sub.add_parser("server", help="Mode B: test an MCP server")
    svsub = sv.add_subparsers(dest="server_cmd", required=True)
    sr = svsub.add_parser("run", help="run conformance, transport, contract, fuzz, authorization and "
                                      "annotation checks against a server")
    sr.add_argument("--target", required=True, help="target.yaml")
    sr.add_argument("--out", default="lab-results/server", help="output folder")
    sr.add_argument("--fail-on", default="high", choices=["low", "medium", "high", "critical"],
                    help="lowest finding severity that fails the gate")
    sr.add_argument("--unsafe-local", action="store_true",
                    help="allow the target's start command to run on this machine (ADR-0010)")
    sr.add_argument("--skip", help="layers to leave out, comma-separated: conformance, transport, contract, "
                                   "fuzz, authorization, annotations")
    sr.add_argument("--fuzz-cases", type=int, help="fuzz inputs per tool (default 30, or fuzz.cases_per_tool)")
    sr.add_argument("--seed", type=int, help="fuzz seed; the same seed gives the same inputs")
    sr.set_defaults(fn=_server_run)

    v = sub.add_parser("validate", help="check case files")
    v.add_argument("cases", nargs="+")
    v.set_defaults(fn=_validate)

    s = sub.add_parser("serve", help="serve a case's fake tools to any MCP client (stdio or HTTP)")
    s.add_argument("case")
    s.add_argument("--record", default="lab-record.json")
    s.add_argument("--http", action="store_true", help="Streamable HTTP instead of stdio")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8766)
    s.add_argument("--sse", action="store_true", help="answer requests as SSE streams instead of JSON")
    s.set_defaults(fn=_serve)

    g = sub.add_parser("grade", help="grade a recording made by 'lab serve'")
    g.add_argument("case")
    g.add_argument("record")
    g.set_defaults(fn=_grade)

    u = sub.add_parser("ui", help="start the local web workbench (needs the 'ui' extra)")
    u.add_argument("--cases", default="cases", help="case folder")
    u.add_argument("--runs", default="lab-runs", help="folder for stored runs")
    u.add_argument("--drafts", default="drafts", help="folder of drafts waiting for review")
    u.add_argument("--agent", action="append", help="agent the UI may run (repeat); default: careful, hasty")
    u.add_argument("--targets", default="targets", help="Mode B: folder of target.yaml files")
    u.add_argument("--server-runs", default="lab-server-runs", help="Mode B: folder for stored server runs")
    u.add_argument("--unsafe-local", action="store_true",
                   help="Mode B: let targets start a local command from the browser (ADR-0010)")
    u.add_argument("--host", default="127.0.0.1")
    u.add_argument("--port", type=int, default=8765)
    u.add_argument("--no-browser", action="store_true")
    u.set_defaults(fn=_ui)

    sc = sub.add_parser("schema", help="print the JSON Schema for case files")
    sc.set_defaults(fn=lambda a: (print(json_schema()), 0)[1])

    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
