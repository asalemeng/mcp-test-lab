---
status: accepted
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: licence comparisons (FOSSA, Snyk, Socket); PyPI and GitHub name search (Dec 2026)
---

# ADR-0019: License the project under Apache-2.0

## Context and problem statement

The lab is meant to be used by companies to test their agents and MCP servers, and to be read by recruiters and contributors. Which open-source licence fits?

## Decision drivers

* Companies must be able to use it without legal review getting stuck.
* Contributors' patents must not become a risk for users.
* Simple to apply.

## Considered options

1. Apache-2.0
2. MIT

## Decision outcome

Chosen option: **1. Apache-2.0.**

Both are permissive and allow commercial use. Apache-2.0 adds an explicit patent grant from every contributor, which ends if that contributor sues over the work, plus a NOTICE file and a trademark limit. Companies' legal teams generally prefer the explicit patent language, and comparable tools (MCPJam, DeepEval) use Apache-2.0.

The repository has `LICENSE` (full text) and `NOTICE`; `pyproject.toml` declares `license = "Apache-2.0"`.

### Consequences

* Good, because users get clear patent rights and companies can adopt the lab easily.
* Bad, because the text is longer than MIT, and redistributors must keep the NOTICE file.
