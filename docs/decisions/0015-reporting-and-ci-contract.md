---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026)
---

# ADR-0015: Reporting and CI contract

## Decision outcome

Every run writes `run.json` (full record), `junit.xml` (one test per case) and `summary.md`; an HTML report follows in v0.2. Exit codes: **0** gate passed; **1** a case failed, or a baselined case now passes; **2** setup error (invalid cases, unknown agent, missing fixture); **3** lab or environment error, such as an unsupported protocol version. A baseline file lists expected failures (XFAIL); a listed case that passes (XPASS) fails the gate so the baseline never goes stale. Reasons and expiry dates per entry follow in v0.2.

Built in v0.1 (`mtl.report`). Changing an exit code or a field of `run.json` is a breaking change and needs a new major version from v1.0.
