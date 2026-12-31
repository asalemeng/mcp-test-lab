---
status: accepted
date: 2026-12-31
decision-makers: Ahmed Salem (project owner)
consulted: ADR-0005, ADR-0021, ADR-0022, ADR-0024
---

# ADR-0025: Release v0.2.0 with what is built; move the rest to v0.3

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
