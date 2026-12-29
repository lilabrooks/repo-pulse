---
type: ADR
title: Validate published response schemas in offline tests
description: Test the published OpenAPI document against valid and contradictory examples.
tags: [adr, api, testing, dependencies]
timestamp: 2026-12-28T07:01:16Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-28. The implementation shipped in
[PR #47](https://github.com/lilabrooks/repo-pulse/pull/47).

# Context

Checking example keys alone missed impossible combinations such as a
token rejection carrying a service retry delay. Clients use these fields
to decide whether a user should replace a credential or wait.

# Decision

Pin [jsonschema](../../requirements.txt) alongside pytest for offline tests
in [ADR 0001](0001-python-web-stack.md). Use its Draft 2020-12 validator
on the response schemas FastAPI actually publishes. Cover examples,
mocked API responses and invalid combinations. Check HTTP headers
against the corresponding response separately. Use local schemas and
fixtures only. Keep the validator out of application code.

# Alternatives considered

Maintaining a custom interpreter for JSON Schema would duplicate the
standard's conditional logic. A one-off manual check would miss later
regressions. Runtime validation would add work to every request.

# Consequences

The shared environment installs an additional pinned test tool and its
transitive dependencies. Review updates through the existing dependency
workflow. Tests exercise the published contract without extra GitHub
requests. They do not establish the frequency of upstream errors.

# Rollback / revisit trigger

Revisit if the OpenAPI dialect changes or the validator stops supporting
the project's Python versions. Replace the validator and retain the
positive and negative cases before removing the pin.
