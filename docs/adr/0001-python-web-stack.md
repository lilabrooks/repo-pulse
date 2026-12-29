---
type: ADR
title: Python web stack
description: FastAPI + uvicorn backend, httpx client, pytest tests, hand-written static frontend.
tags: [stack, dependencies, python]
timestamp: 2026-07-09T00:00:00Z
owner: Lila Brooks
deciders: [Lila Brooks]
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-07-11. Authored by Claude Code per the decision policy.

# Context

Repo Pulse needs a Python backend that serves a JSON API and static files, an HTTP client for the GitHub REST API, and an offline test harness. `docs/GOAL.md` fixes Python 3.12+, a no-Node static frontend, and environment-only secrets, and delegates the framework, HTTP client, and test tooling choices to proposed ADRs. The development machine has Python 3.14 and PyPI access.

# Decision

`make` installs the application and core test dependencies in the project’s
`.venv`. [ADR 0016](0016-testclient-httpx2.md) covers the test client and
the explicit Starlette pin.

- **[FastAPI](../../requirements.txt)** provides routing and serves static files. Repo Pulse explicitly validates the `owner` and `repo` path segments before checking the cache or calling GitHub. A fallback route handles missing or extra segments.
- **[uvicorn](../../requirements.txt)** runs the ASGI server behind `make run`.
- **[Starlette](../../requirements.txt)** provides the web framework components and `TestClient` used by FastAPI.
- **[httpx](../../requirements.txt)** handles GitHub calls. Tests use its `MockTransport` to exercise the same client offline.
- **[httpx2](../../requirements.txt)** supports FastAPI’s in-process `TestClient` for API tests.
- **[pytest](../../requirements.txt)** runs the test suites.
- **[jsonschema](../../requirements.txt)** validates published OpenAPI response schemas in
  offline tests only. See [ADR 0023](0023-validate-openapi.md).

[The core requirements](../../requirements.txt) pin these dependencies so Dependabot can propose explicit version changes. Transitive dependencies are resolved at install time. [ADR 0008](0008-ci-and-repository-security.md) covers installation checks and [ADR 0026](0026-dependency-documentation.md) describes how version changes are checked.

The frontend stays hand-written HTML/CSS/JS under `static/`, served by the backend; no build step, per the goal constraints.

Alternatives considered:

- **Flask + requests**: equally capable, but mocking `requests` cleanly needs an extra library (`responses`) or monkeypatching, and path-param validation is manual. No advantage here.
- **Stdlib only (`http.server` + `urllib`)**: zero dependencies, but hand-rolled routing, JSON handling, and test plumbing bloat exactly the code this app should keep small. Rejected for verbosity, kept as the fallback if dependency weight ever becomes a problem.

# Consequences

The browser tests have a [separate Playwright pin](../../requirements-browser.txt). As described in [ADR 0010](0010-guided-recovery.md), `make browser-install` adds Playwright to the same virtual environment and installs headless Chromium. Neither `make run` nor `make test` requires it.

API tests send requests to FastAPI through HTTPX2 and simulate GitHub
responses through HTTPX. Both steps run offline. Review Dependabot updates
as ordinary dependency changes and verify them with the offline suite.

# Rollback / revisit trigger

If the dependencies become difficult to install or maintain, switch to
the standard library fallback. The [API contract](../specs/api.md)
is framework-neutral.
