---
status: proposed
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026)
---

# ADR-0021: Test design inputs and generation (four ways in, human approval)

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

### Open choices (to be decided by the owner)

| # | Choice | Options | Suggestion |
|---|---|---|---|
| 1 | First import formats | CSV/Excel, Gherkin, Jira/Xray export, TestRail export | CSV/Excel and Gherkin first |
| 2 | Where drafts are reviewed | in the HTML report; a small local review page; as a pull request in Git | Pull request (reviewable, versioned, familiar to developers) |
| 3 | Release | Import and Edge cases in v0.2, Explore and Create from scratch in v0.3; or all in v0.2 | Split over v0.2 and v0.3 |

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
