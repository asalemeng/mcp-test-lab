---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026)
---

# ADR-0018: Markdown in the repository, Word and PDF builds, website later

## Decision outcome

All documents are Markdown in `docs/`, reviewed in pull requests. A build turns them into styled Word and PDF files with a cover, document control and table of contents. A documentation website follows in v0.3; Material for MkDocs is in maintenance mode, so its successor Zensical is the first candidate, to be checked then.

### Consequences

* Good, because documents change in the same pull request as the code they describe.
* Bad, because the Word/PDF build is custom code that must be maintained.
