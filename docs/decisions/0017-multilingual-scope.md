---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026)
---

# ADR-0017: English first; German and Arabic attack packs in v0.3

## Decision outcome

v0.2 ships the English attack pack (`core-en`). v0.3 adds `core-de` and `core-ar`, written by native speakers rather than machine-translated, because attacks depend on idiom and script (right-to-left text, mixed scripts, homoglyphs). Documentation stays in English.

### Consequences

* Good, because German and Arabic coverage is rare in other tools and matches the owner's languages.
* Bad, because each pack needs a native reviewer for every change.
