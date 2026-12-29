---
type: ADR
title: Use HTTPX2 for the FastAPI test client
description: Pin Starlette and HTTPX2 for TestClient while keeping the GitHub client on HTTPX.
tags: [adr, dependencies, testing]
timestamp: 2026-12-27T03:44:54Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26. The dependency change shipped in
[PR #33](https://github.com/lilabrooks/repo-pulse/pull/33).

# Context

FastAPI exposes Starlette’s `TestClient` for in-process API tests.
The [Python job for PR #30](https://github.com/lilabrooks/repo-pulse/actions/runs/52050723197/job/160940893177)
reported a deprecation warning when that client fell back to `httpx`.
The application separately uses `httpx` to contact GitHub.

# Decision

Extend [ADR 0001](0001-python-web-stack.md) by pinning `httpx2==2.18.2`
and `starlette==1.11.2` in the same requirements file as pytest. This
gives new and existing environments the same tested client combination.
Keep HTTPX for the GitHub client and its offline mock transport.
[PR #50](https://github.com/lilabrooks/repo-pulse/pull/50) updates that
pin from `httpx==0.28.1` to `httpx==0.29.0` on 2026-12-28.
Keep the public API and browser test setup unchanged.

# Alternatives considered

Suppressing the warning would leave the deprecated fallback in use.
Migrating outbound requests as well would require separate verification
of transport errors, redirects, authentication and retry behavior.
Leaving Starlette unpinned could keep an older installation with a
deprecated AnyIO import even after HTTPX2 is installed.

# Consequences

The shared virtual environment now contains both HTTP clients.
HTTPX2 serves the test harness. Starlette also runs in the application.
Review updates to both clients and their dependencies for compatibility
and security. Run `pip check` and both test suites with deprecation
warnings treated as errors when changing the client combination.

# Rollback / revisit trigger

Revisit if FastAPI or Starlette changes its test client or if the two
dependency trees conflict. To roll back, remove the two new pins together,
recreate the virtual environment and verify both suites. The original
warning may return.
