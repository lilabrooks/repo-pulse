---
type: ADR
title: Report analytics coverage and validate time windows
description: Expose when each sample was taken, which records contributed and when totals are uncertain.
tags: [adr, analytics, api, frontend]
timestamp: 2026-12-27T03:18:44Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26. The implementation shipped in
[PR #29](https://github.com/lilabrooks/repo-pulse/pull/29).

# Context

A single merged PR can supply the median for a page of 50 closed PRs.
A closed item page can contain mostly PRs. Pagination can omit the final
page, and a future commit date can distort both activity and authorship.
The dashboard needs to show how much evidence supports each number.

# Decision

Keep the request limits, ordering, visibility checks and independent
five-minute caches in [ADR 0012](0012-maintenance-analytics.md) and
[ADR 0013](0013-optional-maintenance-details.md). Extend the
[API](../specs/api.md) with a UTC observation time per response, ranges
of eligible event dates and counts that explain sample coverage. Cache
these fields with the aggregate. Return no identities or raw rows.

When an open PR page proves more results exist without an exact total,
report a lower bound. Leave the derived issue count unknown in that case
or when the two counts conflict. Bound the commit query at both ends.
Exclude known out-of-window dates from totals and participation. Count
undated rows from the bounded query with an explicit caveat. Suppress
incomplete daily trends. Omit impossible future merges from the sample.
A future push leaves activity unknown unless archival takes precedence.

Show evidence next to the statistics, including the number of merges
behind the median and the scope of issue closure and release intervals.
Preserve the existing manual recovery controls.

# Alternatives considered

Fetching every page makes quota costs unpredictable. Treating uncertain
values as zero can make a busy project look inactive. Discarding the whole
dashboard for one uncertain metric hides useful independent evidence.

# Consequences

Clients must handle unavailable counts and an unknown push verdict.
Dates describe the observed sample, which can miss older or unresolved
work. Independent requests can reflect different points in time.

# Rollback / revisit trigger

Revisit if callers require exact totals or fixed cohorts. To revert the API
extension, restore the previous response schema, dashboard and tests together.
