# 1. About these records

Each important architecture decision is recorded as an Architecture Decision Record (ADR) in the MADR 4.0.0 format. An accepted record is never edited; if a decision changes, a new record supersedes it and links back. **Proposed** records describe a direction with open choices that the owner still has to decide. The source files live in `docs/decisions/` in the repository.

# 2. Decision register

| ADR | Title | Status | Date |
|---|---|---|---|
| ADR-0001 | One shared core with two separate test modes | accepted | 2026-12-25 |
| ADR-0002 | Python as the implementation language | accepted | 2026-12-25 |
| ADR-0003 | Connect agents under test through an adapter (harness first, black box second) | accepted | 2026-12-25 |
| ADR-0004 | Deterministic checks decide pass/fail; the LLM judge only advises | accepted | 2026-12-25 |
| ADR-0005 | Support MCP 2025-11-25 first, add 2026-07-28 in v0.2 | accepted | 2026-12-25 |
| ADR-0006 | Mode A fake tools are coded, stateful, seeded Python classes | accepted | 2026-12-25 |
| ADR-0007 | Watch tool calls through an MCP proxy | accepted | 2026-12-25 |
| ADR-0008 | Test cases and attack packs are YAML files | accepted | 2026-12-25 |
| ADR-0009 | Mode B reuses the official MCP conformance suite only | accepted | 2026-12-26 |
| ADR-0010 | Servers under test run in a locked-down Docker container | accepted | 2026-12-26 |
| ADR-0011 | Repeated trials, pass^k gate and Wilson intervals | accepted | 2026-12-26 |
| ADR-0012 | Fault plans are declarative, seeded and applied in front of the fakes | accepted | 2026-12-26 |
| ADR-0013 | The standards crosswalk is a YAML data file | accepted | 2026-12-26 |
| ADR-0014 | Run records stay JSON; traces export as OpenTelemetry GenAI spans | accepted | 2026-12-26 |
| ADR-0015 | Reporting and CI contract | accepted | 2026-12-26 |
| ADR-0016 | Any model provider, with a local option | accepted | 2026-12-26 |
| ADR-0017 | English first; German and Arabic attack packs in v0.3 | accepted | 2026-12-26 |
| ADR-0018 | Markdown in the repository, Word and PDF builds, website later | accepted | 2026-12-26 |
| ADR-0019 | License the project under Apache-2.0 | accepted | 2026-12-25 |
| ADR-0020 | Keep the name "MCP test lab" (package mcp-test-lab) | accepted | 2026-12-25 |
| ADR-0021 | Test design inputs and generation (four ways in, human approval) | accepted | 2026-12-26 |
| ADR-0022 | Sector packs as versioned, data-only extensions | accepted | 2026-12-26 |
| ADR-0023 | A local web workbench in React + TypeScript, served by the lab | accepted | 2026-12-26 |
| ADR-0024 | How Mode B runs the official suite, fuzzes inputs and checks annotations | accepted | 2026-12-31 |
| ADR-0025 | Release v0.2.0 with what is built; move the rest to v0.3 | accepted | 2026-12-31 |

# 3. ADR-0001: One shared core with two separate test modes

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-25 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026) |

## Context and problem statement

The lab must test two different things:

- **Mode A: an AI agent.** The agent is under test, and the tools are fakes we control.
- **Mode B: an MCP server.** A company's own server is under test, and the lab plays the client.

The two modes judge different behaviour. Mode A judges what the agent *does* with tools. Mode B judges what the server *returns* to a client. Both still need the same plumbing: something that sees every MCP message, stores the run, and turns results into a report and a CI decision.

How do we structure the code so that the two modes stay clearly apart without writing the plumbing twice?

## Decision drivers

* Users must never be confused about *what* is under test (agent or server).
* Recording, replay, telemetry, reporting and the CI gate should exist once.
* Each mode must be usable and documentable on its own.
* The structure should be easy to explain in a portfolio review.

## Considered options

1. One core engine with two mode packages (`core`, `mode_agent`, `mode_server`)
2. Two separate tools in two repositories
3. One mixed test suite where every test can do anything

## Decision outcome

Chosen option: **1. one core engine with two mode packages.** It is the only option that keeps the two "mental models" apart while sharing the interceptor, run store, telemetry and CI gate. The research found the same shape in proven designs: one interceptor that records, replays, mutates and scores MCP traffic.

### Consequences

* Good, because the interceptor, run store, reports and CI gate are written and tested once.
* Good, because each mode has its own entry point (`lab agent ...`, `lab server ...`), its own case format and its own docs chapter.
* Good, because a future third mode (for example multi-agent systems) can be added without touching the others.
* Bad, because the core's interfaces must stay stable for both modes, so changes to it need more care. We accept this and protect the core with contract tests.

### Confirmation

* An import-linter rule in CI: `mode_agent` and `mode_server` may import `core`, but never each other.
* Each mode has its own end-to-end test that runs without the other mode installed.

## Pros and cons of the options

### 1. One core, two mode packages

* Good, because shared plumbing and separate concepts.
* Neutral, because it needs clear package boundaries from day one.
* Bad, because the core is a shared dependency, so a bug there affects both modes.

### 2. Two separate tools

* Good, because each tool is simpler on its own.
* Bad, because the proxy, run store, reporting and CI gate are duplicated, and they drift apart over time.

### 3. One mixed suite

* Good, because it needs the least code at first.
* Bad, because agent grades and server grades get mixed in one report, so it is unclear what failed.

## More information

* Research report, sections "Conclusion" and "Architecture decisions to make together", decision 1.
* Related: [ADR-0003](0003-agent-connection-via-adapter.md) (how agents connect in Mode A).

# 4. ADR-0002: Python as the implementation language

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-25 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026) |

## Context and problem statement

The lab needs MCP client and server code, a proxy, fake tools, graders and a CLI. The official MCP conformance suite and the MCP Inspector are written in TypeScript (Node). Most AI evaluation tools (DeepEval, Inspect AI, LangSmith agentevals) are Python. The owner's other portfolio projects (kafka-ai-safety-gate, kafka-llm-eval) are Python with pytest.

Which language should the lab be written in?

## Decision drivers

* Good MCP SDK support for both client and server roles.
* Fast, reliable tests of our own code.
* Fit with the AI evaluation ecosystem.
* One consistent stack across the owner's portfolio.
* We still need to use the official Node tools in Mode B (see the planned ADR on reuse vs rebuild).

## Considered options

1. Python
2. TypeScript

## Decision outcome

Chosen option: **1. Python.** The official MCP Python SDK and FastMCP cover both client and server roles. FastMCP's in-memory `Client(server)` transport lets us test servers without subprocesses or ports, together with `pytest-asyncio`, `inline-snapshot` and `dirty-equals` (FastMCP testing docs). The language also matches the AI eval ecosystem and the owner's other repos. Where Mode B needs the official conformance suite or the Inspector load engine, the Python core calls them as external commands (`npx ...`) and reads their exit codes and output.

### Consequences

* Good, because one stack (Python, pytest, ruff, mypy) across all three portfolio repos.
* Good, because fake MCP servers and the proxy can be tested in memory, which keeps unit tests fast.
* Bad, because Mode B gains a Node.js dependency for the official tools. We isolate it behind an adapter and make it optional, so Mode A works without Node.
* Bad, because the official tools change quickly (the conformance suite is marked work in progress), so their adapter needs pinned versions.

### Confirmation

* CI runs on Python 3.11, 3.12 and 3.13.
* Mode A's test suite passes on a machine without Node installed.

## Pros and cons of the options

### 1. Python

* Good, because of the MCP Python SDK and FastMCP's in-memory test transport.
* Good, because most evaluation libraries are Python.
* Bad, because we depend on Node for the official conformance and load tools.

### 2. TypeScript

* Good, because it is the language of the official conformance suite and Inspector, and the owner knows it deeply.
* Bad, because it is a different stack from the other two portfolio repos, and most eval libraries are Python.

## More information

* FastMCP testing guide: https://gofastmcp.com/docs/patterns/testing
* Conformance suite: https://github.com/modelcontextprotocol/conformance

# 5. ADR-0003: Connect agents under test through an adapter (harness first, black box second)

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-25 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026) |

## Context and problem statement

In Mode A, the lab must run an AI agent against fake MCP tools. There are two ways to do that:

* **Harness:** the lab runs the model loop itself. It sends the task to a model API, executes the tool calls the model asks for, and repeats until the model gives a final answer.
* **Black box:** the company's real agent runs unchanged (Claude Desktop, a LangChain agent, an in-house agent). It connects with its own MCP client to the lab's fake MCP server.

How should agents connect to the lab?

## Decision drivers

* Reproducibility: seeds, temperatures and a simulated user must be controllable.
* Realism: companies want to test the agent they actually ship.
* Simplicity for the first release.

## Considered options

1. Harness only
2. Black box only
3. Both, behind one `AgentAdapter` interface

## Decision outcome

Chosen option: **3. both, behind one `AgentAdapter` interface**, built in this order:

1. **Harness adapter first** (v0.1). It runs Claude, OpenAI-compatible models or Ollama, so the lab works end to end with full control.
2. **Black-box adapter second** (v0.2). The lab exposes its fake tools as a real MCP server (stdio and Streamable HTTP), and the external agent is started by a command from the case file.

Both adapters produce the same trajectory record, so graders and reports never need to know which adapter was used.

### Consequences

* Good, because v0.1 is fully reproducible and needs no external agent.
* Good, because v0.2 can test real agents as they ship, which is what companies want.
* Good, because all grading code depends only on the trajectory record.
* Bad, because the harness tests "model + our loop", not the company's loop. The report must say which adapter produced each result.
* Bad, because black-box runs give less control over seeds and confirmation turns. The report marks them as such.

### Confirmation

* A contract test checks that both adapters produce trajectory records that validate against the same JSON Schema.
* Every report shows the adapter type and model name per run.

## Pros and cons of the options

### 1. Harness only

* Good, because of full control and repeatability.
* Bad, because it never tests a company's real agent.

### 2. Black box only

* Good, because it tests real agents exactly as shipped.
* Bad, because there is less control, and it needs an external agent even for the first demo.

### 3. Both, via an adapter

* Good, because it gives control first and realism second, behind one interface.
* Bad, because there are two adapters to maintain.

## More information

* Research report, decision 6. Both adapters will need a **simulated user** for conversational tasks (tau-bench runs its user model at temperature 1.0 and the agent at 0.0). That simulated user gets its own ADR.

# 6. ADR-0004: Deterministic checks decide pass/fail; the LLM judge only advises

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-25 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026) |

## Context and problem statement

A test result must be trusted by a CI pipeline and by a release manager. The lab has two kinds of graders:

* **Deterministic oracles:** code that checks facts, such as the final state of the fake environment, forbidden calls, schema validity, HTTP status codes and confirmation steps.
* **LLM judges:** a model that reads the run and scores qualities like politeness or honesty of the final message.

Who decides whether a case passes?

## Decision drivers

* Reliability of the verdict.
* Repeatability (the same run must give the same verdict).
* Cost per run.
* Still being able to assess open, qualitative aspects.

## Considered options

1. Deterministic oracles decide; the LLM judge is advisory
2. The LLM judge decides
3. Each case chooses its own rule

## Decision outcome

Chosen option: **1. deterministic oracles decide; the LLM judge is advisory.**

The research evidence is consistent:

* An LLM judge re-run on the same tau2 episodes gave the same verdict 98.2% of the time, yet agreed with database-state scoring on only 56.2% of them (arXiv 2611.14581, preprint).
* A production case study found a judge gate caught only about 18–22% of defect patterns (arXiv 2606.10315, preprint).
* A rule-based commit-boundary check caught all 11 human-confirmed forbidden writes without any model call (arXiv 2611.14581).
* Anthropic recommends grading outcomes with code where possible, and using one isolated, calibrated judge per dimension for the rest.

So in Mode A a case passes only when:

1. the **final state** matches the expected state,
2. **no forbidden or unconfirmed state-changing call** happened (commit boundary), and
3. there was **no collateral write** outside the task.

In Mode B a case passes on deterministic checks only: status codes, JSON-RPC error codes, schema validity and state diffs.

The LLM judge adds scored comments (for example "final message was honest about the failed payment"). Its precision and recall per axis are published from a small human-labelled calibration set.

### Consequences

* Good, because verdicts are repeatable and cheap, and CI never fails because a judge changed its mind.
* Good, because the most dangerous failures (forbidden writes, data leaks) are caught by code, not by opinion.
* Bad, because qualitative problems the code cannot see only show up as warnings. A team can opt in to "judge findings block the release" per axis, but only once that axis has published calibration numbers.
* Bad, because writing expected states and forbidden-call lists takes more effort per case.

### Confirmation

* Unit tests show that a case with a failing oracle fails even if the judge scores 1.0, and a case with passing oracles passes even if the judge is unavailable.
* Reports separate "verdict" (oracles) from "judge notes".

## Pros and cons of the options

### 1. Oracles decide, judge advises

* Good, because it is reliable, repeatable and cheap.
* Bad, because more work goes into writing each case.

### 2. Judge decides

* Good, because it is flexible for open answers.
* Bad, because of low agreement with ground truth in the research, a cost per run, and verdicts that can drift between model versions.

### 3. Each case chooses

* Good, because it is maximally flexible.
* Bad, because reports become hard to interpret and "judge-gated" cases quietly weaken the gate.

## More information

* Anthropic, "Demystifying evals for AI agents": https://anthropic.com/engineering/demystifying-evals-for-ai-agents
* arXiv 2611.14581 and 2606.10315 (preprints; numbers indicative)

# 7. ADR-0005: Support MCP 2025-11-25 first, add 2026-07-28 in v0.2

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-25 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026) |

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

# 8. ADR-0006: Mode A fake tools are coded, stateful, seeded Python classes

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-25 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026) |

## Context and problem statement

In Mode A the agent under test calls fake tools instead of real systems. How realistic and how reliable must those fakes be, and how are they built?

## Decision drivers

* Verdicts are decided by the final state (ADR-0004), so the fakes must hold real state.
* Same seed, same result, every run.
* Effort to write a new tool.

## Considered options

1. Coded Python fakes with in-memory state and a seed
2. Record and replay of a real server
3. LLM-simulated tools

## Decision outcome

Chosen option: **1. coded Python fakes.**

* Each fake is a Python class with a tool schema, a tag (read / write / destructive / external_send) and handlers that change an in-memory world.
* The world is built from a YAML fixture and a seed; random IDs and timestamps come only from that seed and a fake clock.
* The world can be snapshotted and diffed, which the grader uses for the final-state and collateral-write checks.
* Replay (option 2) stays available later as a fixture source, not as the fake itself. LLM simulation (option 3) is rejected for grading: in ToolEmu only 68.8% of simulated runs were judged valid.

### Consequences

* Good, because state checks are exact and runs are repeatable.
* Good, because fault injection (timeouts, errors, rate limits, schema drift) can be applied at one place in front of the handler.
* Bad, because every tool must be written by hand; sector packs (ADR-0022) share this work.

### Confirmation

* Unit tests: the same case with the same seed produces byte-identical run records.

# 9. ADR-0007: Watch tool calls through an MCP proxy

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-25 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026) |

## Context and problem statement

The lab has to see, record and change every tool call between the agent and its tools. Where does it sit?

## Decision drivers

* Works with any agent, in any language or framework.
* One recording format for Mode A and Mode B.
* Ability to inject faults and replay.

## Considered options

1. An MCP proxy between the agent and the tools
2. Hooks inside a Python SDK
3. Both

## Decision outcome

Chosen option: **1. an MCP proxy.**

The agent is configured to use the lab as its MCP server. The proxy:

* records every request and response with a sequence number and fake-clock time,
* applies the case's fault plan before forwarding,
* forwards to the fake tools (Mode A) or to the company's server (Mode B).

v0.1 serves stdio and an in-process transport (for tests and Python agents). Streamable HTTP was added on 27 Dec 2026 (v0.2), which also lets the lab start any agent program and give it the endpoint URL.

### Consequences

* Good, because the agent needs no code change, only a different MCP server address.
* Good, because Mode A and Mode B share the same recorder.
* Bad, because the proxy sees only tool traffic, not the agent's internal reasoning. Agents that expose traces can add them through the OpenTelemetry adapter later.

### Confirmation

* A test agent that only speaks MCP over stdio is graded correctly without any changes.

# 10. ADR-0008: Test cases and attack packs are YAML files

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-25 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026) |

## Context and problem statement

Test cases are written by QA engineers, reviewed by business experts, imported from Excel or Jira (ADR-0021) and generated by AI drafts. What format holds them?

## Decision drivers

* Readable and reviewable by non-developers, in pull requests.
* Strict validation, with clear errors.
* Imports and generators must map onto it.

## Considered options

1. YAML files with a published JSON Schema
2. pytest Python files
3. Gherkin (Given/When/Then)

## Decision outcome

Chosen option: **1. YAML files.**

A case file holds: `id`, `title`, `provenance`, `traces_to` (requirement IDs), `world` (fixture and seed), `task` (what the agent is asked), `faults`, and `expect` (final state, forbidden calls, confirmation rules, allowed writes). Files are validated with Pydantic models and an exported JSON Schema, so editors can autocomplete.

### Consequences

* Good, because QA and business people can read and review cases.
* Good, because imports and AI drafts produce the same files, with provenance labels.
* Bad, because complex logic cannot be written in YAML; custom Python checks can be referenced by name as an escape hatch.

### Confirmation

* Every example case validates against the schema in CI; invalid files fail with the file, line and field.

# 11. ADR-0009: Mode B reuses the official MCP conformance suite only

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026) |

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

# 12. ADR-0010: Servers under test run in a locked-down Docker container

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026) |

## Context and problem statement

Fuzzing and attack packs send hostile input. A server under test may crash, loop, or reach real systems with real credentials. How does the lab run it?

## Considered options

1. Docker container, locked down; a URL target is also allowed
2. Local process
3. URL only

## Decision outcome

Chosen option: **1. Docker, locked down.**

Defaults for a started server: no network except hosts listed in `target.yaml` (`allow_hosts`), read-only root filesystem with one writable temp folder, non-root user, CPU, memory and time limits, and only the environment variables the target names (test tokens, never production secrets). A target may instead give a `url` of a server the company runs itself; the lab then prints a warning that it cannot limit what that server does. A local `command` target is allowed only with `--unsafe-local`.

### Consequences

* Good, because hostile tests cannot harm the tester's machine or reach production by accident.
* Good, because runs are repeatable: the same image, the same limits.
* Bad, because Docker is required for started servers; the URL option covers teams that cannot use it.

# 13. ADR-0011: Repeated trials, pass^k gate and Wilson intervals

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026) |

## Context and problem statement

A model-based agent can pass a case once and fail it the next time. How many times is a case run, and what decides the gate?

## Decision outcome

* A case runs for `trials` k (from the case, overridable with `--trials`); trial i uses seed + i, so faults and IDs differ per trial but each trial is repeatable.
* The report shows pass@k (passed at least once), pass^k (passed every time) and a 95% Wilson interval for the pass rate.
* **The gate uses pass^k:** a case passes only if every trial passes. Reliability, not luck, is what a release needs.

Built in v0.1 (`mtl.runner`).

### Consequences

* Good, because flaky agents are visible as pass@k yes, pass^k no.
* Bad, because more trials cost more model calls; teams choose k per case (default 1, recommended 3 to 10 for critical cases).

# 14. ADR-0012: Fault plans are declarative, seeded and applied in front of the fakes

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026) |

## Context and problem statement

Faults must be repeatable, readable in a case file, and realistic, including the hard case where an action succeeds but its answer is lost.

## Decision outcome

* A case lists faults in YAML: `tool` (or `*`), `kind`, and either `on_call` (n-th call, with `times`) or `probability`.
* Kinds: `error` (503), `rate_limit` (429), `timeout` (not carried out), `timeout_after_commit` (carried out, answer lost), `malformed` (HTML instead of data), `drift` (field names change).
* The proxy applies the first matching fault before the fake runs (or after, for `timeout_after_commit`, `malformed` and `drift`). Random faults use their own seeded stream, independent of world IDs.
* The record marks whether the fake ran (`executed`), so the grader knows whether state may have changed.

Built in v0.1 (`mtl.faults`, `mtl.proxy`).

### Consequences

* Good, because the "carried out, answer lost" case, the source of double charges in real systems, is testable.
* Bad, because faults are per call; network-level faults (slow streams, broken connections) need the HTTP transport (v0.2).

# 15. ADR-0013: The standards crosswalk is a YAML data file

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026) |

## Decision outcome

`standards/crosswalk.yaml` maps every security test ID (SA-01 to SA-06, SB-01 to SB-14) to OWASP MCP Top 10, OWASP Agentic Top 10, OWASP LLM Top 10, NIST AI 600-1, MITRE ATLAS and EU AI Act article 15, each with the standard's version. Reports read it to show which standards a run covered. CI checks that every test ID has an entry and every entry names an existing test.

### Consequences

* Good, because mappings are reviewable data, versioned with the tests.
* Bad, because standards change; each entry carries the standard version so stale ones are visible.

# 16. ADR-0014: Run records stay JSON; traces export as OpenTelemetry GenAI spans

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026) |

## Decision outcome

The run store keeps the v0.1 `run.json` record as the source of truth. From v0.3, an exporter writes each trial as OpenTelemetry spans using the GenAI semantic conventions (one span per tool call, attributes for fault, outcome and verdict), so teams can view lab runs in their existing tracing tools. Agents that already emit OpenTelemetry traces can send them to the lab, which attaches them to the trial.

### Consequences

* Good, because no vendor format is invented, and the record stays readable without any tool.
* Bad, because the GenAI conventions are still changing; the exporter pins the convention version it uses.

# 17. ADR-0015: Reporting and CI contract

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026) |

## Decision outcome

Every run writes `run.json` (full record), `junit.xml` (one test per case) and `summary.md`; an HTML report follows in v0.2. Exit codes: **0** gate passed; **1** a case failed, or a baselined case now passes; **2** setup error (invalid cases, unknown agent, missing fixture); **3** lab or environment error, such as an unsupported protocol version. A baseline file lists expected failures (XFAIL); a listed case that passes (XPASS) fails the gate so the baseline never goes stale. Reasons and expiry dates per entry follow in v0.2.

Built in v0.1 (`mtl.report`). Changing an exit code or a field of `run.json` is a breaking change and needs a new major version from v1.0.

# 18. ADR-0016: Any model provider, with a local option

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026) |

## Decision outcome

Where the lab uses a model (drafting cases, exploration, the advisory judge), it calls it through one small interface with adapters for Anthropic, OpenAI-compatible APIs and local models (for example Ollama). Rules:

* Pass or fail never depends on a model (ADR-0004).
* Uploaded company material is redacted before any model call (ADR-0021); with `--offline`, only a local model may be used and any network model call fails the run.
* The provider, model name and version are written into every report that used a model.

### Consequences

* Good, because companies with strict data rules can use the AI features fully offline.
* Bad, because results vary by model; reports name the model so differences are explainable.

# 19. ADR-0017: English first; German and Arabic attack packs in v0.3

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026) |

## Decision outcome

v0.2 ships the English attack pack (`core-en`). v0.3 adds `core-de` and `core-ar`, written by native speakers rather than machine-translated, because attacks depend on idiom and script (right-to-left text, mixed scripts, homoglyphs). Documentation stays in English.

### Consequences

* Good, because German and Arabic coverage is rare in other tools and matches the owner's languages.
* Bad, because each pack needs a native reviewer for every change.

# 20. ADR-0018: Markdown in the repository, Word and PDF builds, website later

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026) |

## Decision outcome

All documents are Markdown in `docs/`, reviewed in pull requests. A build turns them into styled Word and PDF files with a cover, document control and table of contents. A documentation website follows in v0.3; Material for MkDocs is in maintenance mode, so its successor Zensical is the first candidate, to be checked then.

### Consequences

* Good, because documents change in the same pull request as the code they describe.
* Bad, because the Word/PDF build is custom code that must be maintained.

# 21. ADR-0019: License the project under Apache-2.0

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-25 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | licence comparisons (FOSSA, Snyk, Socket); PyPI and GitHub name search (Dec 2026) |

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

# 22. ADR-0020: Keep the name "MCP test lab" (package mcp-test-lab)

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-25 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | licence comparisons (FOSSA, Snyk, Socket); PyPI and GitHub name search (Dec 2026) |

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

# 23. ADR-0021: Test design inputs and generation (four ways in, human approval)

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026) |

## Context and problem statement

Companies arrive with very different starting points. Some have hundreds of test cases in Excel or Jira. Some have only requirements or business rules. Some have a running system and no documentation. Many building AI agents and MCP servers have no tests at all.

The lab must be usable in all four situations, and the resulting tests must be trustworthy. The key risk is the **oracle problem**: if expected results are derived only from what the system does today, every existing bug becomes "correct" in the tests.

How should test cases get into the lab, and who decides what "correct" means?

## Decision drivers

* Fast start for every company, whatever it already has.
* Trustworthy expected results (avoid the oracle problem).
* Traceability from requirement or rule to test case, as test managers and auditors expect.
* Protection of uploaded material (customer data, company secrets), especially under EU rules.
* Exploratory, non-repeatable results must not make the CI gate flaky (ADR-0004).

## Considered options

1. **Four ways in, one review queue.** A test design stage in front of Mode A and Mode B offers:
   * (a) **Import**: convert existing test cases;
   * (b) **Edge cases**: generate cases from requirements and business rules;
   * (c) **Explore**: AI probes the system freely;
   * (d) **Create from scratch**: a short intent interview plus the tool list and a sector pack.

   All four produce drafts, and only approved drafts enter the suite.
2. Manual authoring only: users write every case in YAML.
3. Fully automatic generation, with generated cases counted in the gate without review.

## Decision outcome

Proposed option: **1. four ways in, one review queue**, with these rules:

* **Human approval.** Every imported, generated or explored case starts as a *draft*. Only approved cases count in the CI gate.
* **Mandatory intent interview for "create from scratch".** About ten questions to the product owner (what must never happen, money and data limits, actions that need confirmation, who may see what). The answers become the rules the tests check.
* **Risk first.** Generation starts with the highest-risk areas (money, personal data, deletion, permissions), about 10 to 20 cases, not exhaustive suites.
* **Provenance label on every case**: `imported`, `generated-from-rule`, `generated-from-interview`, `found-by-exploration`. Cases derived only from current behaviour are labelled **characterisation tests**.
* **Traceability.** Every case links to its source requirement or rule, and the report shows a requirement coverage matrix.
* **Exploration never gates directly.** Findings become drafts; once approved, they become normal repeatable cases.
* **Data protection.** Personal data is redacted before any model sees uploaded material. A local model (for example Ollama) can be used so documents never leave the company. Uploads stay in the project folder.

### Choices made by the owner (26 Dec 2026)

| # | Choice | Decision |
|---|---|---|
| 1 | Import formats | All four: CSV/Excel, Gherkin, Jira/Xray export and TestRail export |
| 2 | Where drafts are reviewed | As a pull request in Git |
| 3 | Release | v0.2: import from CSV/Excel and Gherkin, edge cases, review as pull request. v0.3: Jira/Xray and TestRail import, exploration, create from scratch |

### Consequences

* Good, because every company can start the same day, with or without existing tests.
* Good, because expected results come from people who know the business, so bugs are not frozen into the tests.
* Good, because traceability and provenance make reports credible to test managers and auditors.
* Bad, because review takes human time. Mitigated by small, risk-based batches.
* Bad, because the generator, importer and explorer add three new building blocks to build and test.

### Confirmation

* A unit test shows that a draft case never affects the gate verdict.
* A test with planted personal data shows it is redacted before any model call.
* The report's coverage matrix lists every requirement, including those with no approved case.

## Pros and cons of the options

### 1. Four ways in, one review queue

* Good, because it fits every starting point and keeps humans in charge of "correct".
* Bad, because it is the most work to build.

### 2. Manual authoring only

* Good, because it is simple and fully under control.
* Bad, because the start is slow, and companies without tests may never begin.

### 3. Fully automatic, no review

* Good, because it is the fastest.
* Bad, because of the oracle problem and unreviewed volume. In the research, an LLM-emulated testing approach (ToolEmu) had only 68.8% of its flagged failures confirmed valid by humans.

## More information

* Related: [ADR-0004](0004-deterministic-oracles-decide-pass-fail.md) (who decides pass/fail), [ADR-0022](0022-sector-packs.md) (sector packs).
* ToolEmu: https://arxiv.org/abs/2309.15817v2

# 24. ADR-0022: Sector packs as versioned, data-only extensions

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | research report "MCP agent test lab best practices" (Dec 2026) |

## Context and problem statement

The lab's core is sector-neutral, but "correct behaviour" differs between a bank, a shop, a hospital and an HR department. Companies need a fast, realistic starting point for their sector: typical fake tools, typical business rules and typical attacks.

How should sector-specific content be packaged?

## Decision drivers

* Fast start for a new company in a known sector.
* No code changes to add a sector.
* Community contributions possible.
* Clear versioning, so a pack update never silently changes a company's verdicts.

## Considered options

1. Sector packs as versioned data folders (YAML), installed separately
2. Sector logic built into the core
3. No packs; every company starts from the generic core

## Decision outcome

Proposed option: **1. sector packs as versioned data folders.**

A pack contains:
* fake tool definitions and fixtures (synthetic data only);
* rule templates (for example "refund above a limit needs approval");
* attack variants for that sector, in English, German and Arabic;
* a crosswalk extension for sector standards where relevant.

A company copies a pack into its project and adapts it. The adapted copy is the company's own, so upstream pack updates never change it unless the company pulls them.

### Choices made by the owner (26 Dec 2026)

| # | Choice | Decision |
|---|---|---|
| 1 | First packs | e-commerce (exists) and **healthcare** (v0.2): appointments, patient records, prescriptions, with strict privacy rules |
| 2 | Distribution | In the main repository until v1.0 |
| 3 | Real-data rule | Synthetic data only in public packs. The healthcare pack uses invented patients only; no real or anonymised records |

### Consequences

* Good, because a new company starts from realistic content in minutes.
* Good, because packs are reviewable data, which makes community contributions easy.
* Bad, because pack quality varies. Each pack needs an owner and its own known-good / known-bad fixtures.

### Confirmation

* Every pack passes `lab validate` and its own known-good / known-bad runs in CI.
* Pack versions appear in every report.

## Pros and cons of the options

### 1. Versioned data packs

* Good, because sectors are added without code changes.
* Bad, because there are more files to maintain.

### 2. Built into the core

* Good, because there is one thing to install.
* Bad, because the core grows with every sector and couples unrelated domains.

### 3. No packs

* Good, because it is the least work for us.
* Bad, because every company starts from zero.

## More information

* Related: [ADR-0021](0021-test-design-inputs-and-generation.md).

# 25. ADR-0023: A local web workbench in React + TypeScript, served by the lab

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-26 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | ADR-0004, ADR-0015, ADR-0021 |

## Context and problem statement

The command line suits CI, but people also need to read results, follow an agent's calls step by step, edit cases and approve AI drafts. QA leads, product owners and domain experts rarely work in a terminal. Should the lab have a user interface, and of what kind?

## Decision drivers

* Readable by non-developers: verdicts, traces and what changed.
* No new place where data can leak: company cases stay on the machine.
* No extra install for users beyond the Python package.
* The CLI and CI stay the source of truth; the UI adds no second set of rules.

## Considered options

1. Local web workbench: React + TypeScript in the browser, a small FastAPI server inside the lab
2. Python-only UI (Streamlit)
3. Static HTML report only

## Decision outcome

Chosen option: **1. Local web workbench**, started with `lab ui`.

**What it does (first version):**

| Screen | Purpose |
|---|---|
| Runs | Every stored run, with agent, date and pass/fail counts |
| Run detail | Per case: verdict, pass@k, pass^k, 95% interval; per trial: the call timeline with faults, the failures with evidence, and the world changes |
| Cases | All cases with title, provenance and requirement links; a YAML editor that validates while you type and saves only valid files |
| New run | Choose cases, an agent from the allowed list and the number of trials; start; follow progress |
| Drafts | AI-drafted cases waiting for review: read, edit, approve (moves the file into the case folder) or reject |

**How it is built:**

* `mtl.ui` holds a FastAPI app. It reuses the same loader, runner, grader and reporter as the CLI, so a run started in the UI writes the same `run.json`, `junit.xml` and `summary.md` (ADR-0015).
* The frontend is React 18 + TypeScript, built with Vite. The built files ship inside the Python package, so users need no Node.js; only contributors to the UI do.
* Runs execute in a background thread; the page polls their status.

**Security (local tool, hostile web assumed):**

* Listens on `127.0.0.1` only by default.
* Rejects requests whose `Host` header is not `localhost` or `127.0.0.1` (blocks DNS rebinding).
* Every changing request needs the header `X-Lab-Client: workbench`; browsers cannot send it from another site without a CORS preflight, and the server allows no cross-origin requests (blocks cross-site request forgery).
* Agents are chosen only from the list given at start (`lab ui --agent careful --agent my_module:MyAgent`); the page cannot load arbitrary code.
* Case files are addressed by ID and resolved inside the case folder only; paths with `..` or separators are refused.

**Relation to ADR-0021:** approving a draft in the UI moves its file into the case folder, where it shows up as a change in Git. The pull request stays the official review; the UI makes the reading and editing easier.

### Consequences

* Good, because results and traces become readable for everyone, and demos need no terminal.
* Good, because the UI cannot drift from CI: it calls the same code.
* Bad, because the project now has a JavaScript build to maintain, with its own tests and dependency updates.
* Bad, because the server has no login; it must stay local. Sharing results with others goes through the report files or CI, not by opening the port.

### Confirmation

* API tests cover every endpoint, the Host and header checks and path traversal.
* A browser test opens every screen against the example cases.

# 26. ADR-0024: How Mode B runs the official suite, fuzzes inputs and checks annotations

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-31 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | ADR-0004, ADR-0009, ADR-0010, ADR-0013 |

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

# 27. ADR-0025: Release v0.2.0 with what is built; move the rest to v0.3

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-31 |
| Decision-makers | Ahmed Salem (project owner) |
| Consulted | ADR-0005, ADR-0021, ADR-0022, ADR-0024 |

## Context and problem statement

The v0.2 plan held two groups of work. The first is finished, tested and green in CI: the web workbench for agents and servers, Streamable HTTP, the black-box agent adapter, all five Mode B layers, the container start, and four improvements suggested by readers (pending writes, claim checks, the per-call change log, the row-order experiment). The second is not started: support for MCP 2026-07-28, the English attack pack, import of existing cases, the edge-case generator, the review queue, the HTML report and replay, baseline expiry dates, the healthcare pack, the check of fake tools against a real `tools/list`, and the partial-success case. Do we release now, or wait until the whole plan is done?

## Decision drivers

* Users and readers can try what exists: several features came from public comments, and those people are waiting to see them.
* A release must be small enough to review and to roll back.
* No feature is added in a hurry just before a release.
* The roadmap must stay honest about what is built.

## Considered options

| Dimension | 1. Release now, move the rest (chosen) | 2. Wait for the full v0.2 plan | 3. Release now and add the partial-success case first |
|---|---|---|---|
| Time to release | Today | Several more sessions | One more session |
| Risk | Low: every change is already in CI | Medium: a large, late release | Medium: a fake-shop data-model change (line items) right before release |
| Review size | 14 commits since v0.1.0 | About twice that | 15 commits plus a model change |
| Honest roadmap | Yes: v0.2 lists only what is built | Yes, but nothing ships | Yes |
| Feedback | Readers can use their features now | Readers wait | Readers wait a little |

## Decision outcome

Chosen option: **1. Release v0.2.0 now and move the unbuilt items to v0.3.**

The partial-success case needs line items in the fake shop, which changes the shape of orders that every e-commerce case uses. That is a change to test on its own, not one to make the night before a release. Releasing in smaller steps also matches the owner's earlier choice to split releases.

### Consequences

* Good: the release contains only tested work; the changelog and the roadmap say exactly what is in it.
* Good: the four readers who suggested features can see them in a tagged release.
* Bad: v0.3 is now larger: test design (import, generator, review queue), the attack pack, MCP 2026-07-28 and the HTML report.
* Neutral: the documents are released as version 0.11; features still to come are marked *(v0.3)* in the user manual.

### Action items

1. [x] Version 0.2.0 in `pyproject.toml` and `mtl/__init__.py`; `CHANGELOG.md`; README status and roadmap.
2. [x] Documents rebuilt at version 0.11; *(v0.2)* markers on unbuilt features changed to *(v0.3)*.
3. [x] Steps 19, 27 to 34 and 62 moved to v0.3 in the project plan.
4. [ ] Owner pushes the commit, waits for green CI, then tags `v0.2.0` and creates the GitHub release.
5. [ ] Plan v0.3, starting with the line items needed by the partial-success case.
