# Changelog

All notable changes to this project. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [semantic versioning](https://semver.org/).

## [0.2.0] - 2026-12-31

The release that tests MCP servers as well as agents, from the command line and from the browser. Its scope is recorded in ADR-0025; work planned for v0.2 but not built moved to v0.3.

### Added

**Mode B: test your MCP server before release** (`lab server run --target target.yaml`)

- Five layers: the official MCP conformance suite (through a local proxy that adds the token), Streamable HTTP transport rules, contract checks, seeded fuzzing of tool inputs and JSON-RPC messages, a multi-tenant authorization matrix, and annotation truth (does a tool marked read-only really change nothing?). ADR-0009, ADR-0024.
- Every finding has a severity, redacted evidence (tokens become `***`) and its mapping to the OWASP MCP, Agentic and LLM Top 10, NIST AI 600-1 and EU AI Act article 15 (`standards/crosswalk.yaml`, ADR-0013).
- Servers can be started in a locked-down Docker container (`start.container`: not root, no capabilities, read-only file system, localhost only), so no `--unsafe-local` is needed. ADR-0010.
- `examples/servers/invoicehub`: a multi-tenant MCP server with ten planted flaws and a `--fixed` switch, used as the answer key. The lab finds all ten (86 checks, 34 findings) and none in the fixed server.
- JSON, JUnit and Markdown reports; the gate fails on `high` or worse by default (`--fail-on`).

**Workbench** (`lab ui`, ADR-0023)

- Local web workbench in React and TypeScript: runs call by call, what changed in the world, a case editor with live validation, and review of AI-drafted cases.
- Servers side: targets with tokens hidden, server runs, findings by layer with evidence and standards, and a comparison of two runs (fixed, new, still open).

**Mode A: test an agent**

- Streamable HTTP transport, and a black-box adapter that starts any agent as a command with `{mcp_url}` (`--agent "command:..."`).
- `timeout_commit_later` fault: a write that times out, stays invisible to status checks and lands just before the retry (suggested by Jörg Frohberg). Case EC-010.
- Claim checks (`expect.claims`): a message to the customer must be backed by a successful result the agent had already seen; the failure lists what it had seen (suggested by Tim Juback).
- Collateral writes are checked after every call, so a change outside the task that is reverted before the end still fails (suggested by Zuly Q.).
- Ollama agent for free local models (`examples/agents/ollama_agent.py`), with a 16k context by default.
- `list_customer_orders` tool and the row-order experiment: does an agent refund the older of two identical orders by date or by row? (suggested by Innokenty Bodrov). qwen3:8b followed the date in 10 of 10 trials.

### Changed

- The confirmation check no longer counts a retry that changed nothing (replayed by its idempotency key) as a new commit.
- `run.json` trials include `timeline`, every change with the call that made it; `lab grade` uses it when present.

### Fixed

- InvoiceHub crashed on bytes that are not UTF-8 and on `params` that are a string (found by the lab's own fuzzer).

## [0.1.0] - 2026-12-25

First release: MCP proxy for protocol 2025-11-25, stateful e-commerce fakes, seeded fault injection, commit-boundary grading, YAML cases, JSON and JUnit reports, CI gate, `lab serve` and `lab grade`.

[0.2.0]: https://github.com/asalemeng/mcp-test-lab/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/asalemeng/mcp-test-lab/releases/tag/v0.1.0
