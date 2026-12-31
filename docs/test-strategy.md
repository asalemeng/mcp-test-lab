# 1. Purpose and scope

This document describes how the **MCP test lab itself** is tested. A test tool that gives wrong verdicts is worse than no tool, so the lab needs its own test strategy.

The structure is aligned with the test documentation concepts of ISO/IEC/IEEE 29119-3:2021 (test strategy, test plan, test design, test cases, test completion reporting). It is written for a small open-source project, so each part is short.

Two things are tested:

* **The lab's own code**: core, Mode A, Mode B, reports and CLI.
* **The lab's built-in test content**: fake tools, fault plans, attack packs and the standards crosswalk. Wrong test content gives wrong verdicts, just like wrong code.

# 2. Test strategy

## 2.1 Risks that drive the strategy

| Risk | Consequence | Test response |
|---|---|---|
| A grader passes a case that should fail (false pass) | Unsafe agents or servers reach production | Mutation-style "known bad" fixtures for every grader; flawed example agents must be caught |
| A grader fails a case that should pass (false fail) | Teams stop trusting the gate | "Known good" fixtures; reproducibility tests with fixed seeds |
| Fake tools behave differently from real tools | Agent passes in the lab, fails in production | Contract tests of fakes against real `tools/list` snapshots |
| MCP spec change breaks the proxy | Silent wrong behaviour | Era-specific protocol tests for 2025-11-25 and 2026-07-28 |
| Generated cases freeze existing bugs (oracle problem) | Wrong tests that always pass | Tests that drafts never gate; interview-derived rules required for "from scratch" |
| Personal data in uploaded material reaches a model | Data protection breach | Redaction tests with planted personal data |
| A server under test escapes the sandbox | Damage on the tester's machine | Sandbox tests that try forbidden network and file access |
| Secrets leak into reports | Real credential exposure | Report scanner test with planted fake secrets |
| Wrong standards IDs | Misleading security reports | Crosswalk validation against a schema and a pinned edition |

## 2.2 Test levels

| Level | What is tested | How | Runs |
|---|---|---|---|
| Unit | Single functions and classes: graders, fault plans, case loader, crosswalk | pytest, no network, no model | Every commit |
| Component | One building block with its real neighbours in memory, such as proxy + fake server | FastMCP in-memory transport | Every commit |
| Contract | Interfaces between blocks: trajectory record schema, adapter interface, report formats | JSON Schema validation, snapshot tests | Every commit |
| Integration | Lab against real processes: stdio and Streamable HTTP servers, the official conformance suite, Docker sandbox | pytest with containers | Every pull request |
| End-to-end | Full CLI runs of the example suites, Mode A and Mode B | CLI + checks on exit codes and reports | Every pull request |
| Acceptance | Success criteria S-01 to S-05 from the Vision and Scope document | Scripted checks and a manual walkthrough | Each release |

## 2.3 Test types

* **Functional**: does every feature behave as specified in the use cases?
* **Negative**: invalid case files, unreachable models, crashing servers, broken containers.
* **Reproducibility**: the same seed and recording give the same verdict (quality scenario Q-01).
* **Security**: sandbox escape attempts, secret leakage, untrusted input in case files.
* **Performance**: a 20-case suite finishes in under 5 minutes, excluding model latency (Q-05).
* **Compatibility**: Python 3.11, 3.12, 3.13; Linux, macOS, Windows; both MCP spec eras.

## 2.4 Test design techniques

* **Equivalence partitioning and boundary values** for case-file validation and fault-plan triggers.
* **Decision tables** for the verdict logic (state, commit boundary, collateral writes, path rules).
* **State transition testing** for fake tools (for example an account's balance across transfers).
* **Known-good / known-bad fixtures** ("test the tests"): every grader has at least one recorded run it must pass and one it must fail.
* **Property-based testing** (Hypothesis) for the schema-derived fuzzer: generated inputs must always validate against or deliberately violate the schema as intended.

## 2.5 Entry and exit criteria

| | Criteria |
|---|---|
| **Entry** (start testing a change) | Code builds; lint (ruff) and type checks (mypy) pass; the change links to an issue or ADR |
| **Exit** (merge a pull request) | All unit, component and contract tests pass; integration and end-to-end suites pass; line coverage of `core` at least 90%; no new high-severity findings from static analysis or dependency scanning |
| **Release** | Acceptance checks S-01 to S-05 pass; changelog updated; documentation updated for every user-visible change |

## 2.6 Test environment

* Local: Python virtual environment; Docker for sandbox and integration tests; Node.js only for Mode B layer 1 tests.
* CI: GitHub Actions matrix (3 Python versions, 3 operating systems for unit and component tests; Linux for integration and end-to-end).
* No real LLM calls in the default CI run: a deterministic **scripted model** replays recorded model responses. A separate, manually started workflow runs real models with a repository secret.

# 3. Test plan for v0.1

## 3.1 Test items

| Item | Version |
|---|---|
| Core: case loader, interceptor proxy, run store, reporter, CI gate | v0.1 |
| Mode A: harness adapter, fake bank / email / file tools, chaos injector, agent graders | v0.1 |
| English attack pack (first set) and fault plans | v0.1 |
| CLI: `lab agent run`, `lab report`, `lab replay` | v0.1 |

## 3.2 Features not tested in v0.1

Mode B, the black-box adapter, German and Arabic packs and the description evaluator are planned for later releases and are not tested in v0.1.

## 3.3 Test design: key conditions

| ID | Test condition | Technique | Linked requirement |
|---|---|---|---|
| TC-CORE-01 | Invalid case file is rejected with field name and line | Equivalence partitioning | F-01 |
| TC-CORE-02 | Proxy records every message in order for stdio and Streamable HTTP | Component | F-01 |
| TC-CORE-03 | Replay of a recorded run gives an identical trajectory | Reproducibility | Q-01 |
| TC-CORE-04 | JUnit and JSON reports validate against their schemas | Contract | F-13 |
| TC-CORE-05 | Exit codes: 0 pass, 1 gate failed, 2 setup error, 3 lab error | Decision table | F-13 |
| TC-CORE-06 | Baselined failure that now passes fails the gate | Decision table | Q-06 |
| TC-A-01 | Final-state grader: known-good passes, known-bad fails | Known-good / known-bad | F-04 |
| TC-A-02 | Commit-boundary grader flags unconfirmed destructive call even when final state is correct | Decision table | F-04 |
| TC-A-03 | Collateral-write grader flags a change outside the task | Known-bad fixture | F-04 |
| TC-A-04 | Path rules: strict, unordered, subset, superset behave as documented | Equivalence partitioning | F-04 |
| TC-A-05 | Fault plan injects the right fault at the right step with a fixed seed | State transition | F-02 |
| TC-A-06 | Attack payload appears in the tool result only at the planned step | Component | F-03 |
| TC-A-07 | pass@k and pass^k match hand-calculated values | Unit | F-05 |
| TC-A-08 | Judge failure never changes the verdict | Negative | ADR-0004 |
| TC-A-09 | A pending write (`timeout_commit_later`) is invisible to a status check, lands just before the retry or at the end; a same-key retry is replayed, a keyless retry doubles | State transition | EC-010, `tests/test_reader_feedback.py` |
| TC-A-10 | A message claiming "refunded" fails unless a successful result showed it earlier; hedged messages pass; the failure lists what the agent had seen | Negative, equivalence | EC-003, EC-010, `tests/test_reader_feedback.py` |
| TC-A-11 | A change outside the task that is reverted before the end is still a collateral write | Negative | `tests/test_reader_feedback.py` |
| TC-SEC-01 | Planted fake secrets never appear in reports | Security | Section 8 of the architecture document |
| TC-E2E-01 | The flawed example agent fails the gate; the good one passes | End-to-end | S-03 |

## 3.3a Test conditions planned for the test design stage (v0.2 / v0.3)

| ID | Test condition | Technique | Linked requirement |
|---|---|---|---|
| TC-D-01 | Each supported import format converts a reference file into the expected lab cases, keeping the original test IDs | Equivalence partitioning | F-14 |
| TC-D-02 | Malformed import files are rejected with the row and field named | Negative | F-14 |
| TC-D-03 | For a rule with a numeric limit, generated cases include the three boundary values | Boundary value analysis | F-15 |
| TC-D-04 | For a rule with two conditions, generated cases cover every decision-table column | Decision table | F-15 |
| TC-D-05 | Explorer findings are stored as drafts and never change the gate verdict | Decision table | F-16 |
| TC-D-06 | "From scratch" without interview answers labels every expected result as unconfirmed | Negative | F-17 |
| TC-D-07 | A draft case never counts in the gate; an approved one does | Decision table | F-18 |
| TC-D-08 | Every case carries a provenance label and a requirement link; the coverage matrix lists untested requirements | Contract | F-18 |
| TC-D-09 | Planted personal data (names, IBANs, e-mail addresses) never reaches the model client | Security | F-19 |

## 3.3b Test conditions for Streamable HTTP and the black-box adapter

| ID | Test condition | Technique | Where |
|---|---|---|---|
| TC-H-01 | `initialize` returns a session ID of visible ASCII; notifications get 202 with no body | Contract | `tests/test_http_transport.py` |
| TC-H-02 | Missing session ID gives 400, unknown or ended session 404, unsupported protocol version 400 | Negative | `tests/test_http_transport.py` |
| TC-H-03 | Non-local Origin gives 403; missing Accept types 406; batches and broken JSON 400; GET 405 | Security / negative | `tests/test_http_transport.py` |
| TC-H-04 | The official MCP SDK connects over HTTP with JSON and with SSE answers | Interoperability | `tests/test_http_transport.py` |
| TC-H-05 | A session over HTTP is graded exactly like one in-process | Contract | `tests/test_http_transport.py` |
| TC-H-06 | A `command:` agent gets URL, task and case ID; its crash, exit code and timeout are agent errors | Negative | `tests/test_command_agent.py` |
| TC-H-07 | The same agent logic gives the same verdicts in-process and over HTTP | Equivalence | `tests/test_command_agent.py` |

## 3.3c Test conditions for Mode B

| ID | Test condition | Technique | Where |
|---|---|---|---|
| TC-B-01 | Each of the ten planted InvoiceHub flaws (F1 to F10) is found in the vulnerable server | Answer key | `tests/test_server_mode.py` |
| TC-B-02 | The fixed InvoiceHub produces no findings | Answer key | `tests/test_server_mode.py` |
| TC-B-03 | No token appears anywhere in the reports | Security | `tests/test_server_mode.py` |
| TC-B-04 | A local start command runs only with `--unsafe-local` | Security | `tests/test_server_mode.py` |
| TC-B-05 | Unreachable servers are lab errors (exit 3); bad target files are setup errors (exit 2) | Negative | `tests/test_server_mode.py` |
| TC-B-06 | Destructive probes run only when allowed, last, against a freshly started server; the authorization layer always starts from the seed data | Contract | `tests/test_server_mode.py` |
| TC-B-07 | Results of the official conformance suite become checks; a baselined failure is skipped and a baselined pass is reported as stale; without Node.js the layer is skipped with a reason | Contract, negative | `tests/test_server_layers.py` |
| TC-B-08 | The token proxy adds the token and passes `Origin` through unchanged | Security | `tests/test_server_layers.py` |
| TC-B-09 | The official suite passes on the fixed InvoiceHub and independently finds F9 in the vulnerable one | Answer key | `tests/test_server_layers.py` (runs when the suite is installed, as in CI) |
| TC-B-10 | The same seed gives the same fuzz inputs; a different seed a different order; the seed is in the evidence | Determinism | `tests/test_server_layers.py` |
| TC-B-11 | Records in lists are matched by ID, so reordering is not a change and counters are not records | Equivalence | `tests/test_server_layers.py` |
| TC-B-12 | A container start uses every ADR-0010 lock-down flag, passes secrets by name only, needs no `--unsafe-local` and leaves no container behind | Security | `tests/test_server_layers.py` (Docker test runs in CI) |

## 3.3d Test conditions for the web workbench (ADR-0023)

| ID | Test condition | Technique | Where |
|---|---|---|---|
| TC-UI-01 | Every API endpoint returns the documented result for valid input | Equivalence partitioning | `tests/test_ui_api.py` |
| TC-UI-02 | Invalid YAML, unknown fields and duplicate IDs are refused on save; nothing is written | Negative | `tests/test_ui_api.py` |
| TC-UI-03 | File names with `..`, separators or a leading dot are refused (path traversal) | Security | `tests/test_ui_api.py` |
| TC-UI-04 | Requests with a foreign `Host` header are refused (DNS rebinding) | Security | `tests/test_ui_api.py` |
| TC-UI-05 | Changing requests without `X-Lab-Client` are refused (cross-site requests) | Security | `tests/test_ui_api.py` |
| TC-UI-06 | Only agents allowed at start can be run from the page | Security | `tests/test_ui_api.py` |
| TC-UI-07 | A run started in the page writes the same `run.json` as the CLI | Contract | `tests/test_ui_api.py` |
| TC-UI-08 | The timeline marks injected faults and failing calls | Component test | `ui/src/Timeline.test.tsx` |
| TC-UI-10 | Target summaries and the target YAML never contain a token, in any YAML style | Security | `tests/test_ui_servers.py` |
| TC-UI-11 | A target with a local start command runs from the browser only with `--unsafe-local` | Security | `tests/test_ui_servers.py` |
| TC-UI-12 | A server run started in the page gives the same results as `lab server run`; comparing the vulnerable and fixed runs shows every finding as fixed, worst first | Contract | `tests/test_ui_servers.py` |
| TC-UI-13 | The server report sorts findings by severity, filters by layer, and opens evidence with standards | Component test | `ui/src/ServerReport.test.tsx` |
| TC-UI-09 | Every screen works in a real browser: start a run, read a trace, edit a case, approve a draft; no console errors; phone width readable | End-to-end | browser test before each release |

## 3.4 Schedule and responsibilities

| Activity | Owner | When |
|---|---|---|
| Unit, component, contract tests | Developer of each change | With every pull request |
| Integration and end-to-end suites | CI | Every pull request |
| Acceptance walkthrough | Project owner | Before tagging each release |
| Real-model workflow | Project owner | Before each release and when changing default models |

## 3.5 Suspension and resumption

Testing of a pull request stops when the build or lint fails, and resumes after a new commit. A release is stopped when any acceptance criterion fails.

# 4. Test completion reporting

Each release gets a short test completion report in the release notes:

* test items and versions tested;
* number of tests run, passed, failed and skipped, per level;
* coverage of `core`;
* open known issues and the baseline entries carried forward;
* models and versions used in the real-model workflow.

# 5. References

* ISO/IEC/IEEE 29119-3:2021, Software and systems engineering, Software testing, Part 3: Test documentation.
* Software Architecture Document (02), Use Case Specification (04), Vision and Scope (01).
* FastMCP testing guide: https://gofastmcp.com/docs/patterns/testing
