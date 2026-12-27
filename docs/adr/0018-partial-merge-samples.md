---
type: ADR
title: Preserve summaries when closed pull request analytics fail
description: Keep independent results on closed-list outages and exclude inverted merge dates.
tags: [adr, api, analytics, cache]
timestamp: 2026-12-27T04:18:43Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26. The implementation shipped in
[PR #36](https://github.com/lilabrooks/repo-pulse/pull/36). This decision
changes the closed PR failure rule in [ADR 0012](0012-maintenance-analytics.md).

# Context

The last summary request samples closed pull requests. A service failure
there discarded four independent results. A PR whose recorded merge
precedes creation also prevented any summary until that row left the sample.

# Decision

Replace the all-or-nothing rule only for the closed PR request. On GitHub
5xx, timeout or connection failure, return HTTP 200 with a safe error code
inside `pull_requests` and no merge metrics. Preserve a positive service
retry delay. Show the other cards and offer guidance for a manual refresh.

Keep credential, permission, rate-limit, visibility, redirect and schema
failures on their existing recovery paths. Exclude rows with a merge before
creation, report how many and calculate statistics only over eligible rows.
Keep the future-date filter in [ADR 0014](0014-analytics-evidence.md).

Share the result with [concurrent callers](0015-concurrent-lookups.md).
Do not cache a summary with a failed PR request or inverted dates.
An upstream failure does not clear the secondary throttle streak.
Ordinary bounded samples, future-date exclusions and explicitly disabled
PRs retain their existing successful lookup semantics.

# Alternatives considered

Failing the entire summary hides independent facts. Substituting zero
misstates the evidence. Caching a transient failure delays recovery.
Moving the sample to a separate route would change the dashboard workflow.

# Consequences

Clients must check for a disabled or unavailable sample before reading
merge statistics. A manual refresh of a degraded summary repeats the
lookup and can consume five requests. The dashboard never retries on its own.

# Rollback / revisit trigger

Revisit if repeated refreshes waste quota or clients need a separate PR
endpoint. To revert, restore strict handling of the fifth request and
inverted dates, then update the API, dashboard and tests together.
