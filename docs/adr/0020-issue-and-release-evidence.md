---
type: ADR
title: Distinguish disabled issues and preserve usable observations
description: Report disabled issue tracking, exclude inverted closures and normalize release dates.
tags: [adr, api, github, analytics]
timestamp: 2026-12-27T05:06:18Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-28. The implementation shipped in
[PR #40](https://github.com/lilabrooks/repo-pulse/pull/40).

# Context

An issue tracker that is off can appear empty. A single issue with a
closure before creation can also hide every usable observation on the
page. Separately, Python can parse a release date format that the
dashboard cannot display.

# Decision

After validating public metadata, return `issues.enabled: false` and
`open_issues: null` when `has_issues` is explicitly false. Preserve PR
counts independently. Treat an absent flag as enabled and reject a
non-boolean flag. Show **Disabled** in the summary and retain the existing
disabled response for the optional section.

Exclude an issue closed before creation from the median, seven-day
fraction and event range. Include it once in `skipped_dates` and report
that subset in `inverted` when nonzero. Mark the sample partial and
explain the exclusions. An all-excluded sample has no median or dates.
Malformed timestamps remain errors. Preserve [ADR 0013](0013-optional-maintenance-details.md)'s
five-minute cache for successful sections, including partial ones. No
extra requests are needed. [ADR 0018](0018-partial-merge-samples.md)'s
exception for degraded repository summaries remains unchanged.

Return a browser-readable UTC timestamp for a dated latest release.
Keep its age and displayed date consistent.

# Alternatives considered

A zero suggests an enabled tracker with no open issues. Failing the
section discards the valid rows. Silently dropping bad dates overstates
coverage. Skipping the cache for these successful issue samples would
repeat requests for data unlikely to change on immediate retry.

# Consequences

Clients can distinguish disabled, empty and uncertain counts. The new
exclusion count is part of the existing skipped total. Existing clients
can still reconcile the sample using the same count equation.

# Rollback / revisit trigger

Revisit if GitHub changes the tracker flag or observation format.
To revert, restore the previous issue policy and coordinate API,
dashboard and test changes together.
