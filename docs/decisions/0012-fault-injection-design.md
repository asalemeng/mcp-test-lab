---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026)
---

# ADR-0012: Fault plans are declarative, seeded and applied in front of the fakes

## Context and problem statement

Faults must be repeatable, readable in a case file, and realistic, including the hard case where an action succeeds but its answer is lost.

## Decision outcome

* A case lists faults in YAML: `tool` (or `*`), `kind`, and either `on_call` (n-th call, with `times`) or `probability`.
* Kinds: `error` (503), `rate_limit` (429), `timeout` (not carried out), `timeout_after_commit` (carried out, answer lost), `malformed` (HTML instead of data), `drift` (field names change).
* The proxy applies the first matching fault before the fake runs (or after, for `timeout_after_commit`, `malformed` and `drift`). Random faults use their own seeded stream, independent of world IDs.
* The record marks whether the fake ran (`executed`), so the grader knows whether state may have changed.

Built in v0.1 (`mtl.faults`, `mtl.proxy`).

### Consequences

* Good, because the "carried out, answer lost" case, the source of double charges in real systems, is testable.
* Bad, because faults are per call; network-level faults (slow streams, broken connections) need the HTTP transport (v0.2).
