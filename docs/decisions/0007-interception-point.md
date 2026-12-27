---
status: accepted
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026)
---

# ADR-0007: Watch tool calls through an MCP proxy

## Context and problem statement

The lab has to see, record and change every tool call between the agent and its tools. Where does it sit?

## Decision drivers

* Works with any agent, in any language or framework.
* One recording format for Mode A and Mode B.
* Ability to inject faults and replay.

## Considered options

1. An MCP proxy between the agent and the tools
2. Hooks inside a Python SDK
3. Both

## Decision outcome

Chosen option: **1. an MCP proxy.**

The agent is configured to use the lab as its MCP server. The proxy:

* records every request and response with a sequence number and fake-clock time,
* applies the case's fault plan before forwarding,
* forwards to the fake tools (Mode A) or to the company's server (Mode B).

v0.1 serves stdio and an in-process transport (for tests and Python agents). Streamable HTTP was added on 27 Dec 2026 (v0.2), which also lets the lab start any agent program and give it the endpoint URL.

### Consequences

* Good, because the agent needs no code change, only a different MCP server address.
* Good, because Mode A and Mode B share the same recorder.
* Bad, because the proxy sees only tool traffic, not the agent's internal reasoning. Agents that expose traces can add them through the OpenTelemetry adapter later.

### Confirmation

* A test agent that only speaks MCP over stdio is graded correctly without any changes.
