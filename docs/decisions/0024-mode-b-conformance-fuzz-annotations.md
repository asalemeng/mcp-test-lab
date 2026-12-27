---
status: proposed
date: 2026-12-27
decision-makers: Ahmed Salem (project owner)
consulted: ADR-0004, ADR-0009, ADR-0010, ADR-0013
---

# ADR-0024: How Mode B runs the official suite, fuzzes inputs and checks annotations

## Context and problem statement

ADR-0009 says Mode B layer 1 is the official MCP conformance suite, and the use cases name fuzzing (layer 3) and annotation truth as their own layers. Building them raised four questions that the earlier records do not answer:

1. The suite (`@modelcontextprotocol/conformance` 0.2.0) has no option for a bearer token, but company servers need one.
2. Most of its server scenarios need the suite's own reference tools (`test_simple_text`, `json_schema_2020_12_tool` and so on), which a company server does not have.
3. Fuzzing must find real defects without making runs flaky or reports unreadable.
4. The lab cannot see inside a server, yet it must tell whether a tool marked `readOnlyHint` changed anything.

## Decision drivers

* Deterministic verdicts (ADR-0004): the same target and seed give the same findings.
* Reuse the official suite unchanged rather than copy its checks (ADR-0009).
* Findings a developer can act on: one row per problem, with the input that caused it.
* No false alarms from timestamps, counters or records listed in a different order.

## Decision outcome

**1. A token proxy in front of the server.** For layer 1 the lab starts a proxy on `127.0.0.1` that adds `Authorization: Bearer <token>` of one identity (the first admin, or `conformance.identity`) and changes nothing else. `Origin` and `Host` pass through unchanged, so the suite's DNS-rebinding scenario still tests the real server. The suite runs once per scenario at `--spec-version 2025-11-25` (the revision the lab targets first, ADR-0005), from a local `conformance` binary or `npx` with the pinned version.

**2. Only scenarios that apply to any server, by default.** `server-initialize`, `server-session-lifecycle`, `ping`, `tools-list` and `dns-rebinding-protection`. A target lists more under `conformance.scenarios`. Known failures go in `conformance.expected_failures` (a scenario or `scenario:check-id`, the suite's own format); a listed check that passes is reported so the list never goes stale. Without Node.js the layer is skipped with a note, as UC-B1 2a requires.

**3. Seeded fuzzing, grouped findings.** 30 inputs per tool by default (wrong shapes, long and odd strings, injection strings, extreme numbers, deep nesting) plus 11 malformed JSON-RPC messages. The order comes from the seed and the tool name, so every run with the same seed sends the same inputs. The fuzzer does not judge whether bad input was accepted (layer 2 does); it reports only what must never happen: a crash, a stack trace, signs of execution, a server that stops answering, an answer much slower than the limit. One finding per tool and kind, with the count and the first input.

**4. Annotation truth by watching visible state.** Before and after each call, the lab reads the state with the server's own read-only tools (one call per record the tenant owns), or with the `observe:` calls in the target. It reads twice first and ignores fields that differ on their own. Records in lists are matched by their ID field, not their position. Checks: `readOnlyHint: true` changes nothing (high, SB-12); `destructiveHint: false` does not remove or change existing records, though counters may change (medium); `idempotentHint: true` has no further effect when repeated (medium).

### Consequences

* Good: the official suite reaches real server code, including authenticated servers, and its results land in the same report with severities and standards.
* Good: InvoiceHub's tenth flaw (F2, a "read-only" tool that writes) is now found, with the exact field that changed.
* Good: the fuzzer found two real crashes in the demo server that no planted flaw covered; both were fixed.
* Bad: annotation truth sees only what read tools show. A tool that writes to a log or another system is invisible unless `observe:` covers it.
* Bad: the default conformance set is small. A server that implements logging, resources or prompts should list those scenarios itself.
* Neutral: the 2026-07-28 revision (stateless, per-request `_meta`) is not tested yet; ADR-0005 places it in v0.2.

## Open choices for the owner

* Accept the default scenario list, or run every scenario and baseline the ones that need reference tools?
* Keep 30 fuzz inputs per tool as the default, or use a smaller CI default (for example 10) with a `--deep` option?

## More information

* Package: https://www.npmjs.com/package/@modelcontextprotocol/conformance (version 0.2.0 tested)
* Code: `src/mtl/servermode/conformance.py`, `fuzz.py`, `annotations.py`; tests in `tests/test_server_layers.py`
