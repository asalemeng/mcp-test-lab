---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026)
---

# ADR-0011: Repeated trials, pass^k gate and Wilson intervals

## Context and problem statement

A model-based agent can pass a case once and fail it the next time. How many times is a case run, and what decides the gate?

## Decision outcome

* A case runs for `trials` k (from the case, overridable with `--trials`); trial i uses seed + i, so faults and IDs differ per trial but each trial is repeatable.
* The report shows pass@k (passed at least once), pass^k (passed every time) and a 95% Wilson interval for the pass rate.
* **The gate uses pass^k:** a case passes only if every trial passes. Reliability, not luck, is what a release needs.

Built in v0.1 (`mtl.runner`).

### Consequences

* Good, because flaky agents are visible as pass@k yes, pass^k no.
* Bad, because more trials cost more model calls; teams choose k per case (default 1, recommended 3 to 10 for critical cases).
