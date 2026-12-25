---
status: accepted
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026)
---

# ADR-0005: Support MCP 2025-11-25 first, add 2026-07-28 in v0.2

## Context and problem statement

MCP versions are named by release date. **2025-11-25** is stateful: the client sends `initialize`, both sides agree on capabilities, and a session stays open. **2026-07-28** is stateless: there is no handshake and no session, the client calls `server/discover`, every request carries what it needs, results carry `resultType`, and some error codes changed. Most servers deployed today still speak 2025-11-25. Which versions does v0.1 speak?

## Decision drivers

* Being able to test the servers companies actually run today.
* Time to a first working release.
* Keeping a clean path to the newer version.

## Considered options

1. 2025-11-25 first, 2026-07-28 in v0.2
2. Both versions from the start
3. 2026-07-28 only

## Decision outcome

Chosen option: **1. 2025-11-25 first, 2026-07-28 in v0.2.**

All protocol handling lives in one module, `mtl.protocol`, behind a small interface (`handshake`, `list_tools`, `call_tool`, `map_error`). Fake tools, graders and reporters never see protocol details, so adding 2026-07-28 means adding one new implementation of that interface.

### Consequences

* Good, because v0.1 works against most real servers today.
* Good, because the protocol boundary is explicit and testable.
* Bad, because servers that already moved to 2026-07-28 cannot be tested until v0.2. The lab reports this clearly ("unsupported protocol version") with exit code 3 instead of failing tests.

### Confirmation

* Contract tests run the same fake-tool suite through the protocol interface; in v0.2 the same suite must pass for both versions.
