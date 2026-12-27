---
type: ADR
title: Load issue and release analytics on demand
description: Keep issue closure and release frequency independently loadable with bounded public data.
tags: [adr, api, frontend, github]
timestamp: 2026-12-27T02:56:59Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26. The implementation shipped in
[PR #26](https://github.com/lilabrooks/repo-pulse/pull/26).

# Context

A recent push cannot tell a developer how quickly issues close or how
often a project publishes releases. Fetching every page is expensive
and a permission failure should leave the existing dashboard usable.

# Decision

Keep the [five-request summary](0012-maintenance-analytics.md) and verdict.
Flag the closed PR sample when GitHub returns a link to another page.
Show separate maintenance indicators without a composite score. Offer
independent controls for issue closure and release frequency. Use
`GET /api/maintenance/{owner}/{repo}/{section}` with `issues` or `releases`.
Validate input and cache successful aggregates per section for five minutes.
On each miss, recheck public visibility per [ADR 0006](0006-public-repository-visibility.md)
before fetching at most one page of 100 rows. Keep credentials, raw rows
and identities out of results. Never include draft or prerelease data
in published release statistics.

For the issue sample, request closed items by descending update time,
exclude pull requests, then report median time to closure and the count
closed within seven days. Distinguish disabled issues from an empty sample.
For releases, count published stable releases over the last 365 days and
measure the median gap between those publication dates. Mark incomplete
pages and state the sample size. Missing evidence cannot imply a zero
duration or zero frequency.

Reuse [the existing recovery policy](0011-recovery-policy.md) including
manual retry, shared waits, safe redirects and permission guidance.
Preserve the summary and other successful section after an error.
Discard results after edits or replacement lookups, retaining shared waits.

# Alternatives considered

Loading everything on each lookup spends quota even when only basic
facts are wanted. A combined request makes it harder to isolate failures
and retry just one section. Trusting an earlier summary alone for a new
GitHub request risks reading data after a visibility change.

# Consequences

Each section normally costs two GitHub calls on a miss, plus redirects.
A cache hit uses none. A busy repository can have a partial sample.
Issue closure includes resolutions other than fixes. A release count
covers GitHub releases only. The app has no persistent history.

# Rollback / revisit trigger

Revisit if repeated metadata requests consume too much quota or users need
complete histories. Remove the optional routes, controls and tests together
to restore the summary alone.
