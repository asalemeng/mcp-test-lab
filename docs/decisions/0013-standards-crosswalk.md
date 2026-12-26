---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026)
---

# ADR-0013: The standards crosswalk is a YAML data file

## Decision outcome

`standards/crosswalk.yaml` maps every security test ID (SA-01 to SA-06, SB-01 to SB-14) to OWASP MCP Top 10, OWASP Agentic Top 10, OWASP LLM Top 10, NIST AI 600-1, MITRE ATLAS and EU AI Act article 15, each with the standard's version. Reports read it to show which standards a run covered. CI checks that every test ID has an entry and every entry names an existing test.

### Consequences

* Good, because mappings are reviewable data, versioned with the tests.
* Bad, because standards change; each entry carries the standard version so stale ones are visible.
