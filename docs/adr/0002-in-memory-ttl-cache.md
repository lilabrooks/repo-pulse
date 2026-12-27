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

- Cache normalized summaries in a process-local dict keyed by `owner/repo`, with a 300-second TTL and a small time-injection seam so tests control expiry. No size cap: a local single-user dashboard cannot realistically grow it beyond a handful of entries.
- Support an optional `GITHUB_TOKEN` environment variable (a personal access token shares the [user’s 5,000 requests per hour](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)). The token is attached as a Bearer header at client construction, documented in a committed `.env.example`, and never tracked: `.env` and `.env.*` are git-ignored (with `!.env.example` kept trackable), per the security guardrail. `make run` sources `.env` when present, so the copy-and-fill flow documented in `.env.example` reaches the server environment; an invalid token maps to HTTP 502 with guidance instead of an unhandled 500.

Alternatives considered:

- No cache, token only. Rejected: 12 uncached five-request lookups would consume the entire hourly anonymous quota.
- Disk cache (sqlite or JSON file). Rejected: persistence is a stated non-goal, and stale-on-restart semantics are fine for a local tool.
- HTTP-level caching with ETag/If-None-Match. GitHub [exempts correctly authenticated 304 responses from the primary quota](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api#use-conditional-requests-if-appropriate). A TTL cache hit avoids the network request entirely.

# Consequences

Summaries can be up to 5 minutes stale, which is acceptable for repository vital signs. Cache state vanishes on restart by design. Rollback/revisit trigger: if users need fresher data or memory ever matters, switch to ETag conditional requests behind the same `fetch_summary` seam — the cache is a wrapper, so the swap stays contained.
