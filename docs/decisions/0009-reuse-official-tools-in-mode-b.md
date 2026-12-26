---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026)
---

# ADR-0009: Mode B reuses the official MCP conformance suite only

## Context and problem statement

Mode B tests a company's MCP server. The official `@modelcontextprotocol/conformance` suite already checks protocol rules, and MCP Test Harness (MIT, release 2.0.0) already offers chaos and load tests for servers. What does the lab reuse, and what does it build?

## Considered options

1. Official suite only, as layer 1; build layers 2 to 5
2. Official suite plus MCP Test Harness for chaos and load
3. Build everything

## Decision outcome

Chosen option: **1. Official suite only.**

The official suite runs as layer 1 and its results are mapped into the lab's report. The lab builds what adds most: contract checks (layer 2), schema-derived fuzzing (layer 3), the multi-tenant authorization matrix (layer 4), tool-description evaluation (layer 5) and annotation-truth checks.

### Consequences

* Good, because the spec is checked by the people who write it, and our work goes where competitors are weakest.
* Good, because only one external dependency must be followed across spec versions.
* Bad, because server chaos and load testing are not covered in v0.2; teams that need them can run MCP Test Harness next to the lab. Revisit after v0.3.
