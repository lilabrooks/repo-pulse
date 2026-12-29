---
type: ADR
title: In-memory TTL cache for repo summaries
description: Cache normalized summaries in process memory for 5 minutes; optional GITHUB_TOKEN raises the upstream limit.
tags: [cache, rate-limit, github]
timestamp: 2026-07-09T00:00:00Z
owner: Lila Brooks
deciders: [Lila Brooks]
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-07-11. Authored by Claude Code per the decision policy.

# Context

Unauthenticated GitHub REST calls are limited to 60 requests/hour per IP. A fresh summary normally takes five calls with [maintenance analytics](0012-maintenance-analytics.md), plus one per redirect under [ADR 0011](0011-recovery-policy.md). Repeated lookups of the same repository can quickly exhaust this budget. The goal requires rate-limit friendliness with no database and no persistence beyond memory.

# Decision

- Cache successful results in a process-local dictionary with lowercase keys.
  Each repository address can have three entries. The summary uses
  `owner/repo`. The [optional maintenance sections](0013-optional-maintenance-details.md)
  use `owner/repo/issues` and `owner/repo/releases`. Each entry has its
  own 300-second TTL. Tests can supply the time to control expiry.
- Support an optional `GITHUB_TOKEN` environment variable (a personal access token shares the [user’s 5,000 requests per hour](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)). The token is attached as a Bearer header at client construction, documented in a committed `.env.example`, and never tracked: `.env` and `.env.*` are git-ignored (with `!.env.example` kept trackable), per the security guardrail.

Originally, `make run` sourced the file as shell code. The owner authorized
revisiting this step. [ADR 0025](0025-safe-token-startup.md) proposes the
literal token loader now used by `make run`. FastAPI still reads the token
from the environment and returns HTTP 502 with guidance for an invalid
token. The cache policy is unchanged.

Alternatives considered:

- No cache, token only. Rejected: 12 uncached five-request lookups would consume the entire hourly anonymous quota.
- Disk cache (sqlite or JSON file). Rejected: persistence is a stated non-goal, and stale-on-restart semantics are fine for a local tool.
- HTTP-level caching with ETag/If-None-Match. GitHub [exempts correctly authenticated 304 responses from the primary quota](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api#use-conditional-requests-if-appropriate). A TTL cache hit avoids the network request entirely.

# Consequences

The server reuses a result for up to five minutes. Originally, only a
read of the same key removed an expired entry. [ADR 0015](0015-concurrent-lookups.md)
extends this design with cleanup on other reads and writes and shares
concurrent lookups. Under [ADR 0018](0018-partial-merge-samples.md),
callers share a summary with a failed closed PR sample or inverted
merge dates without caching it. There is no size cap or background
cleanup. Restarting the server clears the cache.

# Rollback / revisit trigger

If users need fresher data or memory use becomes a concern, switch to
ETag conditional requests behind the existing `fetch_summary` interface.
