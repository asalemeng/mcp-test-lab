---
status: accepted
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026)
---

# ADR-0003: Connect agents under test through an adapter (harness first, black box second)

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
