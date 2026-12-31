---
status: accepted
date: 2026-12-31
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
* Neutral: the 2026-07-28 revision (stateless, per-request `_meta`) is not tested yet; it is planned for v0.3.

## Owner's decision on the two open choices (31 Dec 2026)

### Choice A: which conformance scenarios run by default

| Dimension | A1. Five generic scenarios (chosen) | A2. Every scenario, baseline the rest | A3. Every scenario, no baseline |
|---|---|---|---|
| Signal | Every failure is about the server under test | Real failures sit among about 20 baselined ones | Most failures only mean "not the suite's reference server" |
| Maintenance | None for most targets | A baseline per target, to update with each suite release | None, but the gate is unusable |
| Coverage | Initialization, lifecycle, ping, tools/list, DNS rebinding | Everything the suite has, mostly skipped in effect | Everything, mostly noise |
| Extensible | A target lists more under `conformance.scenarios` | Already all on | Already all on |

**Chosen: A1.** A baseline full of entries that can never pass trains people to ignore the baseline, which hides the real failures it exists to track. Servers that implement logging, resources or prompts add those scenarios themselves.

### Choice B: fuzz inputs per tool

| Dimension | B1. 30 everywhere (chosen) | B2. 10 in CI, 30 locally | B3. 100 everywhere |
|---|---|---|---|
| Run time on InvoiceHub (5 tools) | seconds | slightly fewer seconds | tens of seconds |
| Coverage | Every input class (shapes, strings, injection, numbers, nesting) reached for typical schemas | Some classes skipped in CI | More combinations per class |
| Same result locally and in CI | Yes | No: a crash can appear only locally | Yes |
| Configuration | `--fuzz-cases N` for deeper runs | Two defaults to explain | None |

**Chosen: B1.** The time saved by B2 is small, and CI and laptops would disagree on findings, which breaks the lab's promise that a run can be repeated anywhere. Deeper exploration uses `--fuzz-cases` or another `--seed`; the seed is always in the evidence.

### Action items

1. [x] Keep the defaults in `Conformance.scenarios` and `Fuzz.cases_per_tool` unchanged.
2. [ ] Revisit A when the conformance suite gains scenarios that need no reference tools (check with each suite release).
3. [ ] Revisit B if a real target's fuzz layer takes over a minute in CI.

## More information

* Package: https://www.npmjs.com/package/@modelcontextprotocol/conformance (version 0.2.0 tested)
* Code: `src/mtl/servermode/conformance.py`, `fuzz.py`, `annotations.py`; tests in `tests/test_server_layers.py`
