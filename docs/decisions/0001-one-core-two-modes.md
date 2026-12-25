---
status: accepted
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026)
---

# ADR-0001: One shared core with two separate test modes

## Context and problem statement

The lab must test two different things:

- **Mode A: an AI agent.** The agent is under test, and the tools are fakes we control.
- **Mode B: an MCP server.** A company's own server is under test, and the lab plays the client.

The two modes judge different behaviour. Mode A judges what the agent *does* with tools. Mode B judges what the server *returns* to a client. Both still need the same plumbing: something that sees every MCP message, stores the run, and turns results into a report and a CI decision.

How do we structure the code so that the two modes stay clearly apart without writing the plumbing twice?

## Decision drivers

* Users must never be confused about *what* is under test (agent or server).
* Recording, replay, telemetry, reporting and the CI gate should exist once.
* Each mode must be usable and documentable on its own.
* The structure should be easy to explain in a portfolio review.

## Considered options

1. One core engine with two mode packages (`core`, `mode_agent`, `mode_server`)
2. Two separate tools in two repositories
3. One mixed test suite where every test can do anything

## Decision outcome

Chosen option: **1. one core engine with two mode packages.** It is the only option that keeps the two "mental models" apart while sharing the interceptor, run store, telemetry and CI gate. The research found the same shape in proven designs: one interceptor that records, replays, mutates and scores MCP traffic.

### Consequences

* Good, because the interceptor, run store, reports and CI gate are written and tested once.
* Good, because each mode has its own entry point (`lab agent ...`, `lab server ...`), its own case format and its own docs chapter.
* Good, because a future third mode (for example multi-agent systems) can be added without touching the others.
* Bad, because the core's interfaces must stay stable for both modes, so changes to it need more care. We accept this and protect the core with contract tests.

### Confirmation

* An import-linter rule in CI: `mode_agent` and `mode_server` may import `core`, but never each other.
* Each mode has its own end-to-end test that runs without the other mode installed.

## Pros and cons of the options

### 1. One core, two mode packages

* Good, because shared plumbing and separate concepts.
* Neutral, because it needs clear package boundaries from day one.
* Bad, because the core is a shared dependency, so a bug there affects both modes.

### 2. Two separate tools

* Good, because each tool is simpler on its own.
* Bad, because the proxy, run store, reporting and CI gate are duplicated, and they drift apart over time.

### 3. One mixed suite

* Good, because it needs the least code at first.
* Bad, because agent grades and server grades get mixed in one report, so it is unclear what failed.

## More information

* Research report, sections "Conclusion" and "Architecture decisions to make together", decision 1.
* Related: [ADR-0003](0003-agent-connection-via-adapter.md) (how agents connect in Mode A).
