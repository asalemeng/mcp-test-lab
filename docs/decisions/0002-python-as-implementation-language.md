---
status: accepted
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026)
---

# ADR-0002: Python as the implementation language

## Context and problem statement

The lab needs MCP client and server code, a proxy, fake tools, graders and a CLI. The official MCP conformance suite and the MCP Inspector are written in TypeScript (Node). Most AI evaluation tools (DeepEval, Inspect AI, LangSmith agentevals) are Python. The owner's other portfolio projects (kafka-ai-safety-gate, kafka-llm-eval) are Python with pytest.

Which language should the lab be written in?

## Decision drivers

* Good MCP SDK support for both client and server roles.
* Fast, reliable tests of our own code.
* Fit with the AI evaluation ecosystem.
* One consistent stack across the owner's portfolio.
* We still need to use the official Node tools in Mode B (see the planned ADR on reuse vs rebuild).

## Considered options

1. Python
2. TypeScript

## Decision outcome

Chosen option: **1. Python.** The official MCP Python SDK and FastMCP cover both client and server roles. FastMCP's in-memory `Client(server)` transport lets us test servers without subprocesses or ports, together with `pytest-asyncio`, `inline-snapshot` and `dirty-equals` (FastMCP testing docs). The language also matches the AI eval ecosystem and the owner's other repos. Where Mode B needs the official conformance suite or the Inspector load engine, the Python core calls them as external commands (`npx ...`) and reads their exit codes and output.

### Consequences

* Good, because one stack (Python, pytest, ruff, mypy) across all three portfolio repos.
* Good, because fake MCP servers and the proxy can be tested in memory, which keeps unit tests fast.
* Bad, because Mode B gains a Node.js dependency for the official tools. We isolate it behind an adapter and make it optional, so Mode A works without Node.
* Bad, because the official tools change quickly (the conformance suite is marked work in progress), so their adapter needs pinned versions.

### Confirmation

* CI runs on Python 3.11, 3.12 and 3.13.
* Mode A's test suite passes on a machine without Node installed.

## Pros and cons of the options

### 1. Python

* Good, because of the MCP Python SDK and FastMCP's in-memory test transport.
* Good, because most evaluation libraries are Python.
* Bad, because we depend on Node for the official conformance and load tools.

### 2. TypeScript

* Good, because it is the language of the official conformance suite and Inspector, and the owner knows it deeply.
* Bad, because it is a different stack from the other two portfolio repos, and most eval libraries are Python.

## More information

* FastMCP testing guide: https://gofastmcp.com/docs/patterns/testing
* Conformance suite: https://github.com/modelcontextprotocol/conformance
