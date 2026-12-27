---
type: ADR
title: Require public repository metadata
description: Check GitHub visibility before requesting or caching any additional repository data.
tags: [adr, github, privacy]
timestamp: 2026-12-26T21:59:47Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26.

# Context

Repo Pulse supports public repositories only. An optional token can grant access
to private repositories. In an offline reproduction, GitHub returned private
metadata with HTTP 200 and Repo Pulse showed a summary. Depending on an upstream
404 alone did not enforce the [API contract](../specs/api.md).

# Decision

On a cache miss, check GitHub repository metadata before fetching issues,
pull requests, releases or commits. Each [optional maintenance section](0013-optional-maintenance-details.md)
rechecks visibility on its own cache miss, even when the summary is cached.
Require both `visibility: "public"` and
`private: false`. Treat missing, contradictory or non-public visibility data
the same as a missing repository. Return the existing generic 404 and cache
nothing. A configured token never relaxes this check.

# Alternatives considered

- Trusting the token's permissions would allow a user's private repository
  metadata to appear in the dashboard.
- A separate anonymous lookup would use another request and consume the more
  limited anonymous quota.
- Checking after building the summary would fetch unnecessary non-public data.

# Consequences

On a cache miss, a public summary normally takes five GitHub requests
including [the closed PR sample](0012-maintenance-analytics.md).
Each redirect adds a request. The destination must pass the same visibility
check before related requests proceed under [ADR 0011](0011-recovery-policy.md).
The server can return a formerly public summary until its five-minute cache
entry expires under [ADR 0002](0002-in-memory-ttl-cache.md). Expiry does not
clear results already displayed in a browser. The app does not poll for
visibility changes. If GitHub stops returning either field, lookups will fail closed.

# Rollback / revisit trigger

Revisit if GitHub changes the metadata contract or the owner changes the
public-only scope. If a field becomes unreliable, replace the check with
another explicit public visibility signal and retain the rejection tests.
