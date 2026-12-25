---
status: accepted
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026)
---

# ADR-0006: Mode A fake tools are coded, stateful, seeded Python classes

## Context and problem statement

In Mode A the agent under test calls fake tools instead of real systems. How realistic and how reliable must those fakes be, and how are they built?

## Decision drivers

* Verdicts are decided by the final state (ADR-0004), so the fakes must hold real state.
* Same seed, same result, every run.
* Effort to write a new tool.

## Considered options

1. Coded Python fakes with in-memory state and a seed
2. Record and replay of a real server
3. LLM-simulated tools

## Decision outcome

Chosen option: **1. coded Python fakes.**

* Each fake is a Python class with a tool schema, a tag (read / write / destructive / external_send) and handlers that change an in-memory world.
* The world is built from a YAML fixture and a seed; random IDs and timestamps come only from that seed and a fake clock.
* The world can be snapshotted and diffed, which the grader uses for the final-state and collateral-write checks.
* Replay (option 2) stays available later as a fixture source, not as the fake itself. LLM simulation (option 3) is rejected for grading: in ToolEmu only 68.8% of simulated runs were judged valid.

### Consequences

* Good, because state checks are exact and runs are repeatable.
* Good, because fault injection (timeouts, errors, rate limits, schema drift) can be applied at one place in front of the handler.
* Bad, because every tool must be written by hand; sector packs (ADR-0022) share this work.

### Confirmation

* Unit tests: the same case with the same seed produces byte-identical run records.
