---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: ADR-0004, ADR-0015, ADR-0021
---

# ADR-0023: A local web workbench in React + TypeScript, served by the lab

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
