---
type: ADR
title: Guide users through failed repository lookups
description: Distinguish missing repositories, denied access, and upstream failures while preserving the public-only 404.
tags: [adr, github, api, frontend]
timestamp: 2026-12-26T22:09:51Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26.

# Context

A lookup could end with “repository not found” or an unexplained 500. Users
need to know whether to edit the repository name, check access or wait for
GitHub. The [visibility decision](0006-public-repository-visibility.md)
requires identical responses for missing and non-public repositories.

# Decision

Keep the exact generic 404 JSON. The dashboard adds the same correction steps
and an edit action for every repository 404. Never reveal which repositories
exist. Preserve the [token and rate-limit guidance](0005-github-recovery-guidance.md)
and check rate-limit signals before treating a 403 as an access denial.

For a denial, explain how to check public access and, when a token was sent,
how to check its read permissions or try public access without it. For a
service failure, network problem or timeout, give specific next steps.
FastAPI returns a safe detail string and a stable code for these new errors
as defined in the [API spec](../specs/api.md). This lets the UI distinguish
a GitHub outage from a rejected token even when both use HTTP 502.

Render guidance as text. Use a fixed GitHub Status link for service problems.
Do not reflect upstream bodies, exception text, credentials or arbitrary links.
Retries are manual. Errors stay out of the cache.

# Alternatives considered

- Returning more specific visibility errors would disclose repository existence.
- Parsing human-readable messages in JavaScript would tie UI behavior to copy.
- Automatically retrying a failed lookup could waste quota or repeat a denial.

# Consequences

The API and dashboard must agree on error codes. Older clients can keep using
the detail field. The dashboard supplies the extra 404 guidance locally so
API clients retain the exact public-only response.

# Rollback / revisit trigger

Revisit if GitHub changes its error signals or callers need a different
contract. If the UI misclassifies a response, fall back to safe text while
preserving the visibility check and existing token and rate-limit handling.
