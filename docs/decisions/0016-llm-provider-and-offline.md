---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026)
---

# ADR-0016: Any model provider, with a local option

## Decision outcome

Where the lab uses a model (drafting cases, exploration, the advisory judge), it calls it through one small interface with adapters for Anthropic, OpenAI-compatible APIs and local models (for example Ollama). Rules:

* Pass or fail never depends on a model (ADR-0004).
* Uploaded company material is redacted before any model call (ADR-0021); with `--offline`, only a local model may be used and any network model call fails the run.
* The provider, model name and version are written into every report that used a model.

### Consequences

* Good, because companies with strict data rules can use the AI features fully offline.
* Bad, because results vary by model; reports name the model so differences are explainable.
