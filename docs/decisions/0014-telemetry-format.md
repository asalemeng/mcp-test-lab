---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026)
---

# ADR-0014: Run records stay JSON; traces export as OpenTelemetry GenAI spans

## Decision outcome

The run store keeps the v0.1 `run.json` record as the source of truth. From v0.3, an exporter writes each trial as OpenTelemetry spans using the GenAI semantic conventions (one span per tool call, attributes for fault, outcome and verdict), so teams can view lab runs in their existing tracing tools. Agents that already emit OpenTelemetry traces can send them to the lab, which attaches them to the trial.

### Consequences

* Good, because no vendor format is invented, and the record stays readable without any tool.
* Bad, because the GenAI conventions are still changing; the exporter pins the convention version it uses.
