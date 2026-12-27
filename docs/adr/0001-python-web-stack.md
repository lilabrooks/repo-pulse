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

The application and core tests use four direct dependencies. `make` installs them in the project’s `.venv`.

- **FastAPI 0.141.1** provides routing and serves static files. Repo Pulse explicitly validates the `owner` and `repo` path segments before checking the cache or calling GitHub. A fallback route handles missing or extra segments.
- **uvicorn 0.52.0** — the ASGI server behind `make run`.
- **httpx 0.28.1** — the HTTP client for GitHub calls. Its `MockTransport` lets the test suite exercise the real client code path with zero network, which the goal's offline-test criterion requires. Also used by FastAPI's `TestClient`.
- **pytest 9.1.1** — test runner (dev dependency).

`requirements.txt` pins the four direct dependencies so Dependabot can propose explicit version changes. Transitive dependencies are resolved at install time. [ADR 0008](0008-ci-and-repository-security.md) covers installation checks.

The frontend stays hand-written HTML/CSS/JS under `static/`, served by the backend; no build step, per the goal constraints.

Alternatives considered:

- **Flask + requests**: equally capable, but mocking `requests` cleanly needs an extra library (`responses`) or monkeypatching, and path-param validation is manual. No advantage here.
- **Stdlib only (`http.server` + `urllib`)**: zero dependencies, but hand-rolled routing, JSON handling, and test plumbing bloat exactly the code this app should keep small. Rejected for verbosity, kept as the fallback if dependency weight ever becomes a problem.

# Consequences

The browser tests have a separate Playwright pin in `requirements-browser.txt`. As described in [ADR 0010](0010-guided-recovery.md), `make browser-install` adds Playwright to the same virtual environment and installs headless Chromium. Neither `make run` nor `make test` requires it.

Tests and the app share the httpx client abstraction, so GitHub API behavior is testable offline. Dependabot version updates should be reviewed as ordinary dependency changes and verified with the offline suite. Rollback trigger: if the dependency surface causes install or maintenance pain, collapse to the stdlib fallback — the API contract in `docs/specs/api.md` is framework-neutral, so the swap stays contained.
