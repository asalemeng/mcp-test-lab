---
status: accepted
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: licence comparisons (FOSSA, Snyk, Socket); PyPI and GitHub name search (Dec 2026)
---

# ADR-0020: Keep the name "MCP test lab" (package mcp-test-lab)

## Context and problem statement

The working name has been "MCP test lab", with the Python package `mcp-test-lab`, the import package `mtl` and the command `lab`. Before the first public release, the final name must be fixed.

## Decision drivers

* Easy to find for people searching for MCP testing.
* Says what the tool does.
* Free on PyPI and GitHub.
* Not easily confused with other tools.

## Considered options

1. mcp-test-lab (keep)
2. toolproof
3. mcp-crashlab

## Decision outcome

Chosen option: **1. mcp-test-lab.**

All three names were free on PyPI in December 2026. The descriptive name wins on findability and clarity. Similar names exist (MCP Lab, MCP Test Harness, MCP Test Kit), so the README always pairs the name with the positioning line: *the QA-grade test lab for AI agents and MCP servers: deterministic, chaos-tested, traceable*.

### Consequences

* Good, because the name explains itself in search results and on a CV.
* Bad, because it is close to other MCP testing tools; the tagline and the Mode A focus must set it apart.
* The package name should be reserved on PyPI with the first release, so nobody else takes it.
