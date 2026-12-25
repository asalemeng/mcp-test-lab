---
status: accepted
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026)
---

# ADR-0004: Deterministic checks decide pass/fail; the LLM judge only advises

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
