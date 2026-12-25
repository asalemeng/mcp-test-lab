---
status: proposed
date: 2026-12-25
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026)
---

# ADR-0022: Sector packs as versioned, data-only extensions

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

### Open choices (to be decided by the owner)

| # | Choice | Options | Suggestion |
|---|---|---|---|
| 1 | First packs | e-commerce, banking, healthcare, HR, DevOps | e-commerce and banking (match the demos) |
| 2 | Distribution | in the main repository; separate repository; Python packages | in the main repository until v1.0 |
| 3 | Real-data rule | synthetic only; allow anonymised samples | synthetic only in public packs |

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
