# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

MCP test lab (`mtl` package, `lab` command) tests AI agents (Mode A) and MCP servers (Mode B). Verdicts are decided by deterministic code, never by an LLM judge (ADR-0004).

## Commands

Python 3.11+. The editable install is required even for tests: several start `python -m mtl.cli` as a subprocess, which pytest's `pythonpath` setting does not reach.

```bash
pip install -e ".[dev]"
pytest -q
pytest -q tests/test_grader.py                       # one file
pytest -q tests/test_grader.py::test_all_oracles_pass  # one test
```

Tests skip silently when optional tools are missing. To run everything, as CI does:

```bash
pip install mcp                                                # official SDK interop
npm install --global @modelcontextprotocol/conformance@0.2.0   # Mode B layer 1
docker build -t invoicehub:lab examples/servers/invoicehub     # container test
```

Run the lab from the repository root (the example targets use relative paths):

```bash
lab validate examples/cases
lab agent run examples/cases --agent careful              # must exit 0
lab agent run examples/cases --agent hasty                # must exit 1: every case is caught
lab agent run examples/cases --agent careful --filter EC-003 --trials 5
lab server run --target examples/servers/invoicehub/target-fixed.yaml --unsafe-local   # must exit 0
lab server run --target examples/servers/invoicehub/target.yaml --unsafe-local         # must exit 1
lab ui --cases examples/cases --drafts examples/drafts    # workbench on 127.0.0.1:8765
```

CI enforces those four exit codes. Exit codes: 0 pass, 1 gate failed, 2 configuration error, 3 lab or infrastructure error.

Frontend (React + TypeScript, in `ui/`):

```bash
cd ui && npm ci
npm run dev                            # proxies /api to a running `lab ui`
npm run typecheck
npm test                               # one file: npm test -- src/Timeline.test.tsx
npm run build                          # writes ../src/mtl/ui/static
```

The built frontend in `src/mtl/ui/static` is committed. Never edit it by hand; after changing `ui/`, rebuild and commit it, or CI fails.

No Python linter is configured.

## Architecture

### Mode A: test an agent

`case.py` → `runner.py` → `proxy.py` → `grader.py` → `report.py`

For each trial, `run_trial` builds a fresh `World` (seeded data, IDs and fake clock), loads a fake-tool pack from `fakes/`, and wraps it in `LabServer` (`proxy.py`). `LabServer` handles JSON-RPC dicts, records every call and injects faults; it knows nothing about transports. Three ways reach it:

- Python agents (`module:Class` with `run(task, mcp)`) use the in-process client.
- `command:` agents run as a subprocess against a temporary Streamable HTTP endpoint (`http_transport.py`).
- `lab serve` exposes one case to any MCP client over stdio or HTTP and saves a recording for `lab grade`.

`grade()` takes only the expectations, the recorded calls and the world before and after. Its oracles are separate: final state, commit boundary, collateral writes and path rules. A case passes only if every trial passes (pass^k).

### Mode B: test an MCP server

`servermode/target.py` → `engine.py` → `probe.py` → `report.py`

`ServerTester` starts the server (Docker container or local command) and runs the layers in `ORDER`: conformance, transport, contract, annotations, fuzz, authorization. Conformance runs the official Node suite through a local proxy that adds the token. `probe.py` makes the HTTP exchanges used as evidence. `fresh()` restarts the server before destructive probes so they meet known data.

`examples/servers/invoicehub` is the reference target: ten planted flaws, all switched off by `--fixed`. A new check should be caught on the vulnerable server and stay clean on the fixed one.

### Workbench

`ui/server.py` (FastAPI) calls the same loader, runner, grader and reporter as the CLI. Keep it that way: run and grading logic belongs in the core, not here. `ui/store.py` keeps cases, drafts and runs as files and confines paths to their folders. `ui/servers.py` adds the Mode B routes (targets, server runs, compare); it never returns a token, and runs a target's local `start.command` only when the workbench was started with `--unsafe-local`.

## Rules that are easy to break

- **`CallRecord.executed` means the fake handler ran**, not that the agent got an answer. `timeout_after_commit` records `executed=True` and counts as a commit.
- **One confirmation covers one commit.** The grader resets it after each state-changing call that needs confirmation.
- **Fakes enforce physical limits, not business policy.** A fake refuses to refund more than was paid, but allows a refund outside the window; the agent must respect policy and the grader checks it.
- **Tool tags drive grading.** `write`, `destructive` and `external_send` in `@tool(...)` count as state-changing.
- **Runs must be repeatable.** Trial seed is `case.world.seed + trial`; faults use a separate random stream from world IDs. Use `world.clock`, `world.new_id` and `world.rng` in fakes, never real time or global randomness.
- **YAML models forbid unknown fields** (`extra="forbid"`), and errors surface as readable `CaseError` messages. Fixture paths are relative to the case file.
- **Mode B safety (ADR-0010).** A local `start.command` needs `--unsafe-local`; prefer `start.container`. Real targets name an environment variable in `token_env`; literal `token` values are for demo servers only.
- **Tokens must never reach reports.** Redaction lives in `servermode/probe.py`.
- **Standards mappings live in `standards/crosswalk.yaml`** and its test IDs must match `docs/security-test-catalogue.md` (a test checks this). The engine finds the file by its path in the repository, so a non-editable install has no mappings.
- **Workbench security.** The API accepts only local hosts, requires `X-Lab-Client: workbench` on mutating requests, and runs only agents allowed at startup with `--agent`.

## Decisions

Design decisions are recorded in `docs/decisions/` and cited in code as `ADR-00NN`. Read the relevant one before changing: verdicts (0004), MCP versions (0005), fakes and faults (0006), interception (0007), case format (0008), sandboxing (0010), crosswalk (0013), reports and CI (0015), workbench (0023), Mode B layers (0024). `docs/architecture/arc42.md` has the overall view.
