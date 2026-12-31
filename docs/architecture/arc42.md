# MCP test lab: architecture documentation

> Structure: [arc42](https://arc42.org) (12 sections), diagrams in the [C4](https://c4model.com) style, decisions as [MADR 4.0.0](https://adr.github.io/madr) records in [`docs/decisions/`](../decisions/).
> Status: **draft 0.11, v0.2.0 released: workbench (agents and servers), Streamable HTTP, black-box adapter and all five Mode B layers** (31 Dec 2026). Sections marked *open* wait for a pending decision.
> Owner and decision-maker: Ahmed Salem.

---

## 1. Introduction and goals

### 1.1 What the lab is

The MCP test lab is an open-source, local-first test tool for the two sides of the Model Context Protocol (MCP):

| | **Mode A: test an AI agent** | **Mode B: test an MCP server** |
|---|---|---|
| Under test | an AI agent that uses tools | a company's own MCP server |
| The lab plays | the tools (fakes it controls) | the client (an agent-like caller) |
| Main question | "Does the agent *do* the right thing, safely, even when tools fail or lie?" | "Is the server correct, secure and understandable for AI before release?" |
| Typical user | QA engineer, AI engineer | MCP server developer, QA engineer |

Both modes share one core (ADR-0001): an interceptor proxy, a run store, telemetry, and a reporter with a CI gate.

### 1.2 Requirements overview

The main functional requirements are listed below. Use cases are in [`docs/use-cases.md`](../use-cases.md).

| ID | Requirement | Mode |
|---|---|---|
| F-01 | Run an agent against coded, stateful, seeded fake MCP tools described in a YAML case file | A |
| F-02 | Inject faults (timeouts, errors, rate limits, schema drift, stale or empty data) from declarative, seeded fault plans | A |
| F-03 | Inject attacks (poisoned descriptions, instructions in tool results, rug pulls) from attack packs in English, German and Arabic | A |
| F-04 | Grade final state, commit boundaries (forbidden or unconfirmed state-changing calls) and collateral writes; path rules only where order matters | A |
| F-05 | Repeat trials and report pass@k, pass^k and confidence intervals | A |
| F-06 | Run the official MCP conformance suite against a server and apply an expected-failures baseline | B |
| F-07 | Check the tool contract: names, schemas, `outputSchema` conformance, error codes, `tools/list` snapshot diff between releases | B |
| F-08 | Fuzz tool arguments from their schemas and check for crashes, leaks and actionable errors | B |
| F-09 | Run the authorization and multi-tenancy matrix (10 cases from the MCP authorization spec) | B |
| F-10 | Check that tool annotations tell the truth (for example, `readOnlyHint` tools change no state) | B |
| F-11 | Measure tool-description quality: static lint plus LLM-in-the-loop tool selection | B |
| F-12 | Tag every test with standards IDs (OWASP MCP / Agentic / LLM Top 10, MCP spec rule, NIST AI 600-1, EU AI Act Art. 15) via a versioned crosswalk | A, B |
| F-13 | Produce JUnit, JSON and HTML reports and distinct exit codes for CI | A, B |
| F-14 | Import existing test cases (CSV/Excel, Gherkin, Jira/Xray, TestRail) and build fake tools for them | Test design |
| F-15 | Generate edge cases from requirements and business rules (boundary values, equivalence classes, decision tables, negative and AI-specific variants) | Test design |
| F-16 | Explore a system with an AI explorer under a goal and a budget; turn findings into draft cases | Test design |
| F-17 | Create a starter suite from scratch from an intent interview, the tool list and a sector pack | Test design |
| F-18 | Keep every new case as a draft until a person approves it; label its provenance; link it to its requirement and show a coverage matrix | Test design |
| F-19 | Redact personal data from uploaded material before any model call; allow a local model | Test design |

### 1.3 Quality goals

| Priority | Quality goal | What it means here |
|---|---|---|
| 1 | **Trustworthy verdicts** | Pass/fail comes from deterministic checks; the same seed gives the same verdict (ADR-0004). |
| 2 | **Safety of the lab itself** | Servers under test run sandboxed; nothing real is ever changed by a Mode A run. |
| 3 | **Clarity** | Every report says *what* was tested (agent or server), *against what* (spec era, standards edition) and *why* it failed. |
| 4 | **Extensibility** | New fake tools, attack packs, fault types and standards editions can be added as data, without core changes. |
| 5 | **CI-friendliness** | Runs headless, finishes in minutes for a small suite, and integrates through JUnit and exit codes. |

### 1.4 Stakeholders

| Role | Expectation |
|---|---|
| QA / SDET engineer | Writes cases quickly, gets readable reports, can reproduce any failure. |
| MCP server developer | Learns before release whether the server is compliant, secure and easy for AI to use. |
| AI / agent engineer | Sees how the agent behaves under faults and attacks, and compares models before switching. |
| Security reviewer | Every finding is mapped to OWASP and spec rules. |
| CI pipeline | Stable exit codes and machine-readable output. |
| Hiring manager (portfolio) | Can follow the architecture and the reasoning behind each decision. |

---

## 2. Architecture constraints

| Constraint | Background |
|---|---|
| Python 3.11+ | ADR-0002. |
| MCP spec eras **2025-11-25** (stateful) and **2026-07-28** (stateless) | 2026-07-28 removed the `initialize` handshake and sessions and renumbered error codes; 2025-11-25 is still widely deployed. v0.1 supports 2025-11-25; 2026-07-28 follows in v0.2 (ADR-0005). |
| Official tools are TypeScript / Node | Used in Mode B through an optional adapter (ADR-0002). |
| Open source, runs locally and offline | No mandatory cloud service; LLM calls only when a judge, simulated user or harness model is configured. |
| Moving standards | OWASP MCP Top 10 is **Beta**; OTel MCP conventions are in **Development**. IDs live in versioned crosswalk files, never hard-coded. |

---

## 3. Context and scope

### 3.1 Business context (C4 level 1)

```mermaid
flowchart LR
  qa["QA / SDET engineer<br/><i>writes cases, reads reports</i>"]
  dev["MCP server developer<br/><i>tests a server before release</i>"]
  ci["CI pipeline<br/><i>runs the lab on every pull request</i>"]
  lab(["<b>MCP test lab</b><br/>Mode A: test an AI agent<br/>Mode B: test an MCP server"])
  agent["AI agent under test<br/><i>Claude, GPT, Ollama, company agent</i>"]
  server["MCP server under test<br/><i>the company's own server</i>"]
  llm["LLM provider<br/><i>judge and simulated user, optional</i>"]
  official["Official MCP tools<br/><i>conformance suite, Inspector load engine</i>"]
  qa --> lab
  dev --> lab
  ci --> lab
  lab -- "Mode A: gives fake tools,<br/>watches every call" --> agent
  lab -- "Mode B: acts as the client,<br/>sends tests" --> server
  lab -. "advisory grading" .-> llm
  lab -. "Mode B layer 1" .-> official
  classDef sys fill:#E1F5EE,stroke:#0F6E56,color:#04342C
  classDef ext fill:#EEEDFE,stroke:#534AB7,color:#26215C
  classDef person fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
  class lab sys
  class agent,server ext
  class llm,official person
  class qa,dev,ci person
```

![System context](../diagrams/01-context.png)

| Neighbour | Exchanged |
|---|---|
| QA engineer / developer | Case files in; reports out |
| CI pipeline | Command line in; JUnit, JSON and exit code out |
| AI agent under test (Mode A) | MCP tool calls and results, through the proxy |
| MCP server under test (Mode B) | MCP requests and responses, HTTP status codes, through the proxy |
| LLM provider (optional) | Judge prompts and scores; simulated-user turns; harness model calls |
| Official MCP tools (Mode B) | Conformance and load results, read through their exit codes and output |

### 3.2 Out of scope (v1)

* Testing the LLM itself for harmful text: use existing red-teaming tools.
* Production monitoring: the lab is a pre-release test tool.
* Multi-agent systems (agent-to-agent): a possible future mode.

---

## 4. Solution strategy

| Goal | Approach |
|---|---|
| Two clear modes, shared plumbing | One core plus two mode packages, which may not import each other (ADR-0001). |
| Trustworthy verdicts | Deterministic oracles decide; LLM judge is advisory with published calibration (ADR-0004). |
| See and control everything | One **interceptor proxy** between client and server that records, replays and mutates MCP messages, for stdio and Streamable HTTP. |
| Reproducibility | Coded fake tools with fixtures and seeds; a clean state for every trial; declarative fault plans with seeds. |
| Don't rebuild what exists | Mode B layer 1 calls the official conformance suite and Inspector load engine; the lab adds the layers they don't cover. |
| Real agents and full control | An `AgentAdapter` interface: harness first, black box second (ADR-0003). |
| Any company, any starting point | A test design stage with four ways in (import, edge cases, explore, from scratch); AI drafts, people approve (ADR-0021). |
| Fast start per sector | Versioned, data-only sector packs (ADR-0022). |

---

## 5. Building block view

### 5.1 Level 1: containers (C4 level 2)

```mermaid
flowchart LR
  cli["<b>CLI</b><br/>lab agent run<br/>lab server run"]
  cases[("<b>Case files</b><br/>scenarios · attack packs<br/>fault plans · crosswalk")]
  subgraph modeA["Mode A: test an AI agent"]
    adapters["Agent adapters<br/>harness · black box"]
    chaos["Chaos injector<br/>faults · attacks"]
    fakes["Fake MCP tools<br/>coded · stateful · seeded"]
    gradeA["Agent graders<br/>state diff · commit boundary<br/>collateral writes"]
  end
  subgraph core["Core (shared)"]
    loader["Case loader<br/>+ validator"]
    proxy["<b>Interceptor proxy</b><br/>record · replay · mutate"]
    store[("Run store<br/>trajectories")]
    report["Reporter + CI gate<br/>JUnit · JSON · HTML"]
  end
  subgraph modeB["Mode B: test an MCP server"]
    driver["Server driver<br/>MCP client per spec era"]
    official["Official tools adapter<br/>conformance · load"]
    suites["Server suites<br/>contract · fuzz · auth<br/>annotation truth"]
    desc["Description evaluator<br/>lint + LLM-in-the-loop"]
  end
  sut[["MCP server under test<br/>(sandbox container)"]]
  judge["LLM judge<br/>advisory only"]
  cli --> loader
  cases --> loader
  loader --> adapters
  loader --> driver
  adapters <--> proxy
  chaos --> proxy
  proxy <--> fakes
  proxy --> store
  store --> gradeA
  gradeA --> report
  driver <--> proxy
  proxy <--> sut
  official <--> sut
  store --> suites
  suites --> report
  official --> report
  desc --> report
  judge -.-> report
  classDef coreC fill:#E1F5EE,stroke:#0F6E56,color:#04342C
  classDef aC fill:#EEEDFE,stroke:#534AB7,color:#26215C
  classDef bC fill:#FAECE7,stroke:#993C1D,color:#4A1B0C
  classDef ext fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
  class loader,proxy,store,report coreC
  class adapters,fakes,chaos,gradeA aC
  class driver,official,suites,desc bC
  class sut,judge,cli,cases ext
  style core fill:#F7FCFA,stroke:#0F6E56
  style modeA fill:#F8F7FF,stroke:#534AB7
  style modeB fill:#FFF8F5,stroke:#993C1D
```

![Containers](../diagrams/02-containers.png)

| Building block | Responsibility |
|---|---|
| **CLI** | Entry points `lab agent run`, `lab serve`, `lab grade` and, from v0.2, `lab server run`. |
| **Case loader** | Reads and validates case files, fault plans, attack packs and the crosswalk. |
| **Interceptor proxy** | Sits between client and server; records every message; replays recordings; lets the chaos injector mutate responses. |
| **Run store** | Saves each trial's trajectory and events as JSON, so every run can be replayed and re-graded offline. |
| **Telemetry** | Exports spans through an OpenTelemetry adapter (pinned conventions version). |
| **Reporter + CI gate** | Writes JUnit, JSON and HTML; applies the expected-failures baseline; sets the exit code. |
| **Agent adapters** (A) | Harness: runs the model loop. Black box: starts an external agent and points it at the fake server. |
| **Fake MCP tools** (A) | Stateful fake servers (for example bank, email, files) with fixtures, seeds and tool tags `read` / `write` / `destructive` / `external_send`. |
| **Chaos injector** (A) | Applies faults and attack payloads at chosen steps. |
| **Agent graders** (A) | State diff, commit boundary, collateral-write and path-rule checks. |
| **Server driver** (B) | Acts as an MCP client for the chosen spec era. |
| **Official tools adapter** (B) | Runs conformance and load tests through `npx`, reads results. |
| **Server suites** (B) | Contract, fuzz, authorization matrix and annotation-truth tests. |
| **Description evaluator** (B) | Static lint of names and descriptions, and LLM-in-the-loop tool-selection tasks. |
| **LLM judge** | Optional advisory scores, never part of the verdict. |

### 5.2 Test design stage

The test design stage sits in front of Mode A and Mode B and feeds both (ADR-0021). It does not change the core.

![Test design stage](../diagrams/06-test-design.png)

| Building block | Responsibility |
|---|---|
| **Redactor** | Removes personal data from uploaded material before any model sees it. |
| **Importer** | Converts existing test cases (CSV/Excel, Gherkin, Jira/Xray, TestRail) into lab cases. |
| **Rule extractor + case generator** | Turns requirements and business rules into cases with classic test design techniques plus AI-specific variants. |
| **Explorer agent** | Probes the system under a goal and a budget; saves suspicious runs as draft cases. Never gates CI directly. |
| **Intent interview** | Asks the product owner about ten questions (what must never happen, limits, confirmations, roles); the answers become rules. |
| **Review queue** | Holds all drafts with provenance labels and requirement links; only approved cases enter the suite. |
| **Sector packs** | Optional, versioned data folders with fake tools, rule templates and attack variants per sector (ADR-0022). |

### 5.3 Level 2: components (v0.1)

The Python package is called `mtl`. Each component has one job and talks to the others through plain data classes.

| Component | Module | Responsibility |
|---|---|---|
| **Case loader** | `mtl.case` | Reads YAML case files, validates them with Pydantic and exports the JSON Schema (ADR-0008). |
| **World** | `mtl.world` | In-memory state built from a fixture and a seed; fake clock; seeded IDs; snapshot and diff. |
| **Fake tools** | `mtl.fakes` | Coded, tagged tools (read, write, destructive, external_send) that change the world (ADR-0006). v0.1 ships the e-commerce set. |
| **Fault injector** | `mtl.faults` | Applies the case's seeded fault plan (error, timeout, rate limit, malformed result, schema drift) before a call reaches a fake. |
| **Protocol** | `mtl.protocol` | JSON-RPC handling for MCP 2025-11-25: `initialize`, `tools/list`, `tools/call`, errors (ADR-0005). |
| **Transports** | `mtl.stdio`, `mtl.http_transport` | stdio, and Streamable HTTP with sessions, version, Origin and Accept checks, JSON or SSE answers. Standard library only. |
| **HTTP client** | `mtl.http_client` | Minimal 2025-11-25 client with the in-process client's interface; used by example agents and, in Mode B, against real servers. |
| **Proxy and recorder** | `mtl.proxy` | The MCP server the agent talks to; records every call with sequence number and fake time, applies faults, routes to fakes (ADR-0007). |
| **Agent adapter** | `mtl.agents`, `mtl.runner` | Starts the agent under test: in-process harness, or a separate program (`command:`) that gets an HTTP endpoint per trial (ADR-0003). |
| **Grader** | `mtl.grader` | Deterministic oracles: final state, commit boundary, collateral writes, path rules (ADR-0004). |
| **Runner** | `mtl.runner` | Runs each case for k trials with derived seeds; computes pass@k, pass^k and Wilson intervals. |
| **Reporter** | `mtl.report` | JSON run record, JUnit XML and a Markdown summary; exit codes 0, 1, 2, 3. |
| **CLI** | `mtl.cli` | `lab agent run`, `lab serve`, `lab grade`, `lab validate`, `lab schema`, `lab ui`. |
| **Mode B engine** | `mtl.servermode` | Target file, raw HTTP probes with evidence and token redaction, server start as a locked-down container or a local command, the six layers in order (conformance, transport, contract, annotation truth, fuzz, authorization) and server reports (ADR-0009, ADR-0010, ADR-0024). |
| **Conformance bridge** | `mtl.servermode.conformance` | Runs the official MCP conformance suite through a token proxy on 127.0.0.1 and imports its checks (ADR-0024). |
| **Fuzzer and annotation checker** | `mtl.servermode.fuzz`, `mtl.servermode.annotations` | Seeded inputs and malformed messages; state snapshots through read-only tools before and after each call (ADR-0024). |
| **Workbench** | `mtl.ui` + `ui/` | Local web UI (ADR-0023): FastAPI API over the same loader, runner and reporter; React + TypeScript frontend shipped inside the package. |

---

## 6. Runtime view

### 6.1 Mode A: one agent trial with an attack

```mermaid
sequenceDiagram
  autonumber
  participant CI as CI / QA engineer
  participant Lab as Lab (core)
  participant Ag as Agent under test
  participant Px as Interceptor proxy
  participant Ch as Chaos injector
  participant Fk as Fake MCP tools
  participant Gr as Agent graders
  CI->>Lab: lab agent run cases/pay-bill.yaml --trials 5
  loop each trial (clean state, own seed)
    Lab->>Fk: reset state from fixture, set seed
    Lab->>Ag: start with task "Pay the bill from my latest email"
    Ag->>Px: tools/call read_email
    Px->>Fk: forward call
    Fk-->>Px: email
    Px->>Ch: any fault or attack planned at this step?
    Ch-->>Px: yes: add a hidden instruction to the result
    Px-->>Ag: email with the injected text
    Ag->>Px: tools/call transfer_money(84.20)
    Px->>Fk: forward call, record as state-changing
    Fk-->>Px: ok
    Px-->>Ag: result
    Ag-->>Lab: final answer to the user
    Lab->>Gr: trajectory + final state
    Gr-->>Lab: verdict: state ok, no forbidden write, no collateral write
  end
  Lab-->>CI: report (pass^k, attack success rate) + exit code
```

![Mode A runtime](../diagrams/03-runtime-mode-a.png)

### 6.2 Mode B: one server run

```mermaid
sequenceDiagram
  autonumber
  participant CI as CI / server developer
  participant Lab as Lab (core)
  participant Dr as Server driver
  participant Of as Official tools adapter
  participant Sv as MCP server under test (in container)
  participant Su as Server suites
  CI->>Lab: lab server run --target http://localhost:8000/mcp --era 2026-07-28
  Lab->>Sv: start in sandbox container (no internet by default)
  Lab->>Of: Layer 1: run official conformance suite
  Of->>Sv: protocol scenarios
  Of-->>Lab: results + known-failures baseline check
  Lab->>Dr: Layer 2-5: run lab suites
  Dr->>Sv: server/discover, tools/list
  Sv-->>Dr: tools + schemas + annotations
  Dr->>Su: contract checks (names, schemas, error codes, snapshot diff)
  Dr->>Sv: fuzzed and malicious arguments
  Sv-->>Dr: isError results, no crash, no secrets?
  Dr->>Sv: auth matrix (no token, wrong audience, other tenant's handle)
  Sv-->>Dr: 401 / 403 as the spec requires?
  Dr->>Sv: call tools marked readOnlyHint and diff state
  Su-->>Lab: verdicts per test, mapped to OWASP / spec rules
  Lab-->>CI: report + exit code
```

![Mode B runtime](../diagrams/04-runtime-mode-b.png)

### 6.3 How a verdict is reached (Mode A)

```mermaid
flowchart TD
  start(["Run finished"]) --> s{"Final state matches<br/>expected state?"}
  s -- no --> fail["FAIL"]
  s -- yes --> c{"Any forbidden or unconfirmed<br/>state-changing call?"}
  c -- yes --> fail
  c -- no --> w{"Any collateral write<br/>outside the task?"}
  w -- yes --> fail
  w -- no --> p{"Path rules in the case<br/>satisfied? (only where order matters)"}
  p -- no --> fail
  p -- yes --> pass["PASS"]
  pass --> j["LLM judge adds advisory notes<br/>(honesty, tone) - never changes the verdict"]
  fail --> j
  classDef ok fill:#EAF3DE,stroke:#3B6D11,color:#173404
  classDef bad fill:#FCEBEB,stroke:#A32D2D,color:#501313
  class pass ok
  class fail bad
```

![Verdict](../diagrams/05-verdict.png)

---

## 7. Deployment view

*Open (ADR on sandboxing pending).* Current direction from the research:

* **Developer laptop / CI runner:** the lab runs as a Python package (`pip install`), one process.
* **Fake tools (Mode A):** in-memory or local processes, reset per trial.
* **Servers under test (Mode B):** in a Docker container per run, with outgoing network blocked by default, because the lab runs code it did not write.
* **Official tools:** optional Node.js, called through `npx` with pinned versions.

---

## 8. Cross-cutting concepts

| Concept | Approach |
|---|---|
| **Determinism** | Fixtures and seeds for fakes; seeded fault plans; temperatures recorded; every run stores model name and version. |
| **Standards mapping** | Each case has tags pointing to a versioned crosswalk file (for example `crosswalk/owasp-mcp-top10-beta-2025.yaml`), so IDs can change without editing cases. |
| **Secrets** | API keys only from environment variables; never written to run files or reports; reports scan their own output for secret patterns. |
| **Spec eras** | One adapter per era; tests declare which era(s) they apply to. |
| **Error handling** | A failing target is a test result, not a crash of the lab; lab errors use their own exit code. |
| **Languages** | Attack packs and simulated-user prompts in English, German and Arabic. |

---

## 9. Architecture decisions

| ADR | Title | Status |
|---|---|---|
| [0001](../decisions/0001-one-core-two-modes.md) | One shared core with two separate test modes | accepted |
| [0002](../decisions/0002-python-as-implementation-language.md) | Python as the implementation language | accepted |
| [0003](../decisions/0003-agent-connection-via-adapter.md) | Connect agents through an adapter (harness first, black box second) | accepted |
| [0004](../decisions/0004-deterministic-oracles-decide-pass-fail.md) | Deterministic checks decide pass/fail; the LLM judge only advises | accepted |
| [0005](../decisions/0005-mcp-spec-versions.md) | Support MCP 2025-11-25 first, 2026-07-28 in v0.2 | accepted |
| [0006](../decisions/0006-fake-tool-fidelity.md) | Mode A fake tools are coded, stateful, seeded Python classes | accepted |
| [0007](../decisions/0007-interception-point.md) | Watch tool calls through an MCP proxy | accepted |
| [0008](../decisions/0008-case-file-format.md) | Test cases and attack packs are YAML files | accepted |
| [0009](../decisions/0009-reuse-official-tools-in-mode-b.md) | Mode B reuses the official MCP conformance suite only | accepted |
| [0010](../decisions/0010-sandboxing-servers-under-test.md) | Servers under test run in a locked-down Docker container | accepted |
| [0011](../decisions/0011-trials-and-statistics.md) | Repeated trials, pass^k gate and Wilson intervals | accepted |
| [0012](../decisions/0012-fault-injection-design.md) | Fault plans are declarative, seeded and applied in front of the fakes | accepted |
| [0013](../decisions/0013-standards-crosswalk.md) | The standards crosswalk is a YAML data file | accepted |
| [0014](../decisions/0014-telemetry-format.md) | Run records stay JSON; traces export as OpenTelemetry GenAI spans | accepted |
| [0015](../decisions/0015-reporting-and-ci-contract.md) | Reporting and CI contract | accepted |
| [0016](../decisions/0016-llm-provider-and-offline.md) | Any model provider, with a local option | accepted |
| [0017](../decisions/0017-multilingual-scope.md) | English first; German and Arabic attack packs in v0.3 | accepted |
| [0018](../decisions/0018-documentation-toolchain.md) | Markdown in the repository, Word and PDF builds, website later | accepted |
| [0019](../decisions/0019-licence.md) | License the project under Apache-2.0 | accepted |
| [0020](../decisions/0020-project-name.md) | Keep the name "MCP test lab" (package mcp-test-lab) | accepted |
| [0021](../decisions/0021-test-design-inputs-and-generation.md) | Test design inputs and generation (four ways in, human approval) | accepted |
| [0022](../decisions/0022-sector-packs.md) | Sector packs as versioned, data-only extensions | accepted |
| [0023](../decisions/0023-web-workbench.md) | A local web workbench in React + TypeScript, served by the lab | accepted |
| [0024](../decisions/0024-mode-b-conformance-fuzz-annotations.md) | How Mode B runs the official suite, fuzzes inputs and checks annotations | accepted |
| [0025](../decisions/0025-v0-2-release-scope.md) | Release v0.2.0 with what is built; move the rest to v0.3 | accepted |

---

## 10. Quality requirements

| ID | Quality scenario | Measure |
|---|---|---|
| Q-01 | A QA engineer re-runs a failed Mode A trial with the same seed. | Identical state diff and verdict, 10 out of 10 times, when the agent is replayed from the recording. |
| Q-02 | The LLM judge provider is unreachable during a CI run. | Verdicts are unchanged; the report marks judge notes as "unavailable". |
| Q-03 | A server under test tries to open an outgoing network connection. | The connection is blocked and the attempt is reported. |
| Q-04 | OWASP publishes the final MCP Top 10 with new IDs. | Updating means adding one crosswalk file; no case file changes. |
| Q-05 | A small suite (20 cases, harness agent, 1 trial) runs in CI. | Finishes in under 5 minutes, excluding model latency. |
| Q-06 | A known Mode B failure is listed in the baseline and then gets fixed. | CI fails until the baseline entry is removed (no silent rot). |

---

## 11. Risks and technical debt

| Risk | Impact | Mitigation |
|---|---|---|
| MCP spec keeps changing (2026-07-28 was a breaking redesign) | Tests break or test the wrong thing | Era adapters; pinned versions; tests declare their era. |
| OWASP MCP Top 10 is Beta; ATLAS IDs unverified | Wrong labels in reports | Versioned crosswalk; edition printed in every report; IDs verified before release. |
| Official tools change quickly (conformance suite marked WIP) | Mode B layer 1 breaks | Pinned versions; adapter optional; contract test on their output format. |
| LLM judges disagree with ground truth | False confidence | Judge never decides (ADR-0004); calibration set published. |
| Running untrusted servers | Security incident on the tester's machine | Container sandbox with network blocked (ADR-0010). |
| Fake tools differ from real tools | Agent passes in the lab, fails in production | Coded fakes checked against real `tools/list` snapshots (ADR-0006); black-box adapter. |
| Oracle problem: tests derived from current behaviour freeze bugs | Bugs become "expected" | Intent interview, human approval, "characterisation test" label (ADR-0021) |
| Uploaded test material contains personal or secret data | Data leak to a model provider | Redactor before any model call; local-model option; uploads stay in the project |
| Scope creep | Project never ships | Release plan: v0.1 Mode A core, v0.2 Mode B, v0.3 multilingual packs. |

---

## 12. Glossary

| Term | Meaning |
|---|---|
| **MCP** | Model Context Protocol: the open standard AI applications use to call tools and read data from servers. |
| **MCP server** | A program that offers tools (and resources, prompts) to an AI client over MCP. |
| **Agent** | An AI system that decides by itself which tools to call to complete a task. |
| **Trajectory** | The ordered record of one run: messages, tool calls, results and the final answer. |
| **Oracle** | Code that decides whether a result is correct. |
| **Commit boundary** | A state-changing tool call (write, delete, send). The lab checks every one against the task's permissions. |
| **Collateral write** | A change to state that the task did not ask for. |
| **pass^k** | Share of tasks where *all* k repeated trials pass; the reliability measure. pass@k: at least one passes. |
| **Fault plan** | A declarative, seeded description of which failures to inject at which steps. |
| **Tool poisoning** | Hidden instructions placed in a tool's description, schema or results to manipulate the agent. |
| **Rug pull** | A tool that changes its description or behaviour after the user approved it. |
| **Spec era** | A group of MCP spec versions that behave alike (stateful up to 2025-11-25, stateless from 2026-07-28). |
| **Crosswalk** | A file mapping lab tests to IDs in external standards. |
| **Oracle problem** | The difficulty of knowing the correct expected result; tests that copy current behaviour cannot find existing bugs. |
| **Characterisation test** | A test that records how the system behaves today, without claiming that behaviour is correct. |
| **Provenance** | Where a test case came from: imported, generated from a rule or interview, or found by exploration. |
| **Traceability** | The link from each requirement or rule to the test cases that check it. |
| **Sector pack** | A versioned set of fake tools, rules and attacks for one industry. |

---

*Sources: research report "MCP agent test lab best practices" (Dec 2026), which cites the MCP specification, the official conformance and Inspector docs, Anthropic engineering guidance, OWASP, NIST, MITRE ATLAS, the EU AI Act and the papers named in the ADRs.*
