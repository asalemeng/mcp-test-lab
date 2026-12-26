---
status: accepted
date: 2026-12-26
decision-makers: Ahmed Salem (project owner)
consulted: research report "MCP agent test lab best practices" (Dec 2026); competitor check (25 Dec 2026)
---

# ADR-0010: Servers under test run in a locked-down Docker container

## Context and problem statement

Fuzzing and attack packs send hostile input. A server under test may crash, loop, or reach real systems with real credentials. How does the lab run it?

## Considered options

1. Docker container, locked down; a URL target is also allowed
2. Local process
3. URL only

## Decision outcome

Chosen option: **1. Docker, locked down.**

Defaults for a started server: no network except hosts listed in `target.yaml` (`allow_hosts`), read-only root filesystem with one writable temp folder, non-root user, CPU, memory and time limits, and only the environment variables the target names (test tokens, never production secrets). A target may instead give a `url` of a server the company runs itself; the lab then prints a warning that it cannot limit what that server does. A local `command` target is allowed only with `--unsafe-local`.

### Consequences

* Good, because hostile tests cannot harm the tester's machine or reach production by accident.
* Good, because runs are repeatable: the same image, the same limits.
* Bad, because Docker is required for started servers; the URL option covers teams that cannot use it.
