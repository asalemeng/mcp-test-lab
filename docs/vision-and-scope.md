# 1. Purpose of this document

This document explains **why** the MCP test lab exists, **who** it is for, **what** it will and will not do, and **how** success is measured. It is the starting point for all other project documents.

# 2. Background

## 2.1 What MCP is

The Model Context Protocol (MCP) is the open standard that AI applications use to call tools and read data. An **MCP server** offers tools, such as "read email" or "create invoice". An **AI agent** decides on its own which of those tools to call to complete a task.

## 2.2 The problem

AI agents now take real actions: they send money, delete data and email customers. When they get it wrong, the damage is real. In April 2026, an AI coding agent deleted a company's production database and its backups in a single API call, ignoring instructions not to run destructive commands. Gartner expects more than 40% of agentic AI projects to be cancelled by the end of 2027 because of escalating costs, unclear business value or inadequate risk controls.

At the same time, companies are building their own MCP servers so that AI can use their products. Those servers are a new attack surface. OWASP now keeps a dedicated **MCP Top 10** (currently Beta) and a **Top 10 for Agentic Applications 2026**.

## 2.3 The gap

The research behind this project (see the reference list) found that existing tools each cover one slice:

* The official **MCP Inspector** and **conformance suite** check protocol behaviour, but run no AI model and do not test authorization on the server side in depth.
* **Red-teaming tools** such as promptfoo test for attacks, partly through hosted services.
* **Evaluation frameworks** such as DeepEval or LangSmith score recorded runs, but do not provide fake, controllable MCP environments with fault injection.

No open-source tool combines fake MCP tools, deterministic fault injection, trajectory grading and a CI gate. None documents multilingual (English, German, Arabic) attack packs.

## 2.4 Market comparison (December 2026)

A check of current tools in December 2026 confirmed the gap and showed where others are stronger.

| Capability | MCP Inspector | MCPJam | mcp-eval | promptfoo | LangWatch Scenario | DeepEval | This lab |
|---|---|---|---|---|---|---|---|
| Tests MCP servers | manual | yes | yes | attacks | no | recorded runs | Mode B |
| Tests agents end to end | no | partly | partly | red team | yes | partly | Mode A |
| Generates cases | no | yes | yes | attacks | partly | from documents | yes, four ways in |
| CI gate with JUnit | CLI | yes | yes | yes | yes | yes | yes |
| Fake, stateful, seeded tools | no | no | no | no | no | no | yes |
| Seeded fault injection in front of the agent | no | no | no | no | no | no | yes |
| Final-state and collateral-change checks | no | no | no | no | no | no | yes |
| Verdict from code, not a judge | no | yes, on tool calls; judge optional | partly | partly | judge, plus code assertions | judge | yes, on state and calls |
| Server-side multi-tenant authorization matrix | no | OAuth checks | no | no | no | no | yes |
| Imported test cases with requirement traceability | no | no | no | no | no | no | yes |
| English, German and Arabic attack packs | no | no | no | no | no | no | yes |

"no" means the capability was not found in the tool's own documentation, not that it is proven missing.

**Hands-on check of the closest tools (25 December 2026):**

* **MCPJam** runs a real model against your real MCP server. Cases assert on tool calls: which tool, which arguments, the first tool, never called, no tool errors, with an optional LLM judge. It has no fake tools, no world state and no fault injection.
* **LangWatch Scenario** runs your agent against a simulated user. A judge model passes or fails the conversation against written criteria; code assertions such as "this tool was called" can be added, and tool answers can be scripted to make a test repeatable. Scripted answers have no state, and no fault injection was found.
* **MCP Test Harness** (release 2.0.0, MIT) tests MCP servers, not agents, and has no LLM judge. Its chaos tests inject delays, 503 errors, truncation and schema drift, and it has authorization helpers (`assert_tool_denied`, `assert_authorization_boundary`). It overlaps strongly with Mode B.

**Result:** checking *which tools were called* is common, and a deterministic verdict is not unique. What none of them offers is checking *what the agent actually changed*: a stateful fake world, faults injected in front of the agent (including "carried out, answer lost"), and grading by final state, collateral changes and one confirmation per commit. Mode B must differentiate on depth (the 10-case multi-tenant matrix, annotation truth, standards mapping) or reuse MCP Test Harness where it already covers a layer (input to ADR-0009).

**Where others are stronger:** MCPJam covers 16 client configurations and over 170 models, LangWatch offers a no-code interface for product managers, and the hosted platforms (Maxim, Braintrust and others) bring dashboards and production monitoring. Judge-based tools are faster to start with, because a case needs only a description, not an expected state.

**Positioning:** *the QA-grade test lab for AI agents and MCP servers: deterministic, chaos-tested, traceable, multilingual.* The lab reuses official tools where they exist (the MCP conformance suite is Mode B layer 1) and builds first what no other tool offers: a stateful fake world, faults injected in front of the agent, and grading by what the agent changed (final state, collateral changes, commit boundary).

# 3. Vision

> **Test both sides of MCP before release, the way professional teams test software: repeatable cases, deterministic verdicts, mapped to recognised standards, and a gate in CI.**

# 4. The two modes

| | Mode A: test an AI agent | Mode B: test an MCP server |
|---|---|---|
| Under test | An AI agent that calls tools | A company's own MCP server |
| The lab plays | Fake tools it fully controls | The client |
| Main question | Does the agent do the right thing, safely, even when tools fail or lie? | Is the server correct, secure and understandable for AI? |
| Example finding | "The agent followed a hidden instruction in an email and sent 500 euros." | "Tenant B's token can read tenant A's data." |

Both modes share one core: an interceptor proxy, a run store, telemetry, and a reporter with a CI gate (ADR-0001).

## 4.1 Getting tests in: four ways, whatever the company already has

A **test design stage** in front of both modes adapts the lab to any company and sector (ADR-0021):

| Way in | The company has | The lab does |
|---|---|---|
| 1. Import | existing test cases | converts them and builds fake tools |
| 2. Edge cases | requirements or business rules | generates boundary, negative and decision-table cases |
| 3. Explore | a running system | an AI explorer probes freely; findings become drafts |
| 4. Create from scratch | nothing, or only documents | intent interview + tool list + sector pack produce a starter suite for the top risks |

The principle: **AI does the typing, the expert does the judging.** Every new case is a draft until a person approves it, carries a provenance label and links to the requirement or rule it checks. Optional **sector packs** (e-commerce, banking, healthcare, HR, DevOps) give a realistic starting point (ADR-0022).

# 5. Stakeholders and users

| Stakeholder | Need | What the lab gives them |
|---|---|---|
| QA / SDET engineer | Test non-deterministic AI like normal software | YAML cases, automatic grading, JUnit reports |
| MCP server developer | Find problems before customers do | Conformance, contract, fuzz and authorization layers |
| AI engineer | Compare models before switching | Same suite, several models, pass^k per model |
| Security reviewer | Evidence mapped to standards | Every finding tagged with OWASP, MCP spec and NIST IDs |
| Engineering manager | Decide whether to ship | A clear gate: pass or fail, with reasons |

# 6. Scope

## 6.1 In scope

* Mode A: fake stateful MCP tools, fault plans, attack packs, trajectory and state grading, repeated trials.
* Mode B: official conformance as layer 1; contract, fuzz, authorization, annotation-truth and tool-description layers on top.
* Reports in JUnit, JSON and HTML; distinct exit codes; an expected-failures baseline.
* Standards crosswalk: OWASP MCP Top 10 (Beta), OWASP Agentic Top 10 2026, OWASP LLM Top 10 2025, MCP spec security rules, NIST AI 600-1, MITRE ATLAS, EU AI Act Article 15.
* Attack packs in English, German and Arabic.
* Test design stage: import, edge-case generation, exploration, creation from scratch, human review, traceability and redaction of uploaded material.
* Sector packs as optional, versioned data.

## 6.2 Out of scope

* Testing models for harmful text in general (existing red-teaming tools do this).
* Production monitoring.
* Multi-agent (agent-to-agent) systems in version 1.
* A hosted service: the lab runs locally and in the user's own CI.

# 7. Release plan

| Release | Content |
|---|---|
| v0.1 | Core (MCP proxy for 2025-11-25, run store, JSON and JUnit reports, CI gate); Mode A with harness adapter; fake e-commerce tools (orders, refunds, customer email); seeded fault plans; commit-boundary grading; YAML cases |
| v0.2 | Local web workbench (runs, traces, case editor, draft review; ADR-0023); Mode B layers 1 to 4 (conformance, contract, fuzz, authorization); Mode A black-box adapter; Import and Edge-case generation; review queue; e-commerce and healthcare packs |
| v0.3 | Tool-description evaluator; Explore and Create-from-scratch; German and Arabic packs; documentation website |

# 8. Success criteria

| ID | Criterion |
|---|---|
| S-01 | A new user runs the first Mode A example in under 10 minutes using the user manual. |
| S-02 | The same seed reproduces the same verdict in 10 out of 10 runs. |
| S-03 | The flawed example agent is caught by the CI gate; the good one passes. |
| S-04 | Every built-in security test is mapped to at least one standard ID. |
| S-05 | The repository meets the OpenSSF Best Practices "passing" criteria. |
| S-06 | A company with no tests gets an approved starter suite for its top risks within one working day. |

# 9. Document set

| No. | Document | Purpose |
|---|---|---|
| 01 | Vision and Scope (this document) | Why, who, what, success criteria |
| 02 | Software Architecture Document | arc42 structure with C4 diagrams |
| 03 | Architecture Decision Records | Every key decision with options and reasons |
| 04 | Use Case Specification | What users do with the lab, including failure paths |
| 05 | Test Strategy and Test Plan | How the lab itself is tested, aligned with ISO/IEC/IEEE 29119-3 |
| 06 | Security Test Catalogue | Built-in security tests and their standards mapping |
| 07 | User Manual (draft) | Tutorial, how-to guides, reference and explanation |

# 10. References

* Research report "MCP agent test lab best practices", December 2026.
* Gartner press release, 25 June 2025: "Over 40% of agentic AI projects will be canceled by end of 2027".
* TechRepublic, 4 May 2026: "AI Agent Reportedly Deletes Company's Entire Database".
* OWASP MCP Top 10: https://owasp.org/www-project-mcp-top-10/
* MCPJam Inspector: https://github.com/MCPJam/inspector
* MCP Test Harness: https://github.com/vaquarkhan/mcp-test-harness
* MCPJam Evaluate docs: https://docs.mcpjam.com/inspector/evals
* LangWatch Scenario tool-call testing: https://langwatch.ai/scenario/testing-guides/tool-calling/
* lastmile-ai mcp-eval: https://github.com/lastmile-ai/mcp-eval
* promptfoo MCP plugin: https://www.promptfoo.dev/docs/red-team/plugins/mcp/
* LangWatch Scenario: https://github.com/langwatch/scenario
* DeepEval Synthesizer: https://deepeval.com/docs/golden-synthesizer
* OWASP Top 10 for Agentic Applications 2026: https://genai.owasp.org/top-10-for-agentic-applications-2026/
* MCP specification 2026-07-28: https://modelcontextprotocol.io/specification/2026-07-28
