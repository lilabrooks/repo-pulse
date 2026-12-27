---
type: ADR
title: Keep summaries available when pull requests are disabled
description: Skip both PR lists when public metadata explicitly disables pull requests.
tags: [adr, github, analytics, api]
timestamp: 2026-12-27T04:17:41Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26. The implementation shipped in
[PR #36](https://github.com/lilabrooks/repo-pulse/pull/36).

# Context

GitHub lets maintainers [disable pull requests](https://github.blog/changelog/2026-02-13-new-repository-settings-for-configuring-pull-request-access/).
On 2026-12-26, public metadata for `torvalds/linux`, `chromium/chromium`
and `github/roadmap` showed `has_pull_requests: false`. Both open and
closed PR lists returned 404. Treating that as a missing repository
discarded the entire summary. A 404 alone cannot establish the setting.

# Decision

After the [public visibility check](0006-public-repository-visibility.md),
skip the two PR requests in [ADR 0012](0012-maintenance-analytics.md)
only for an explicit boolean `false`. Return `pull_requests: {"enabled": false}`
in place of the sample. Keep the open PR count, derived issue count and
inactivity null. Omit the lower bound because no page was observed.
Explain this in the dashboard. Fetch releases and commits as usual and
cache this successful summary normally. Keep optional sections independent.

If the flag is missing or true, keep the normal PR lookup and its existing
error handling. Reject non-boolean values as malformed metadata.

# Alternatives considered

Guessing from a 404 could conceal a permission failure. Assuming no PRs
would present unobserved counts as zero and could misstate the issue count.
Fetching every issue to recover the total would exceed the request budget.

# Consequences

A fresh summary for these repositories normally costs three GitHub
requests. API clients must check the disabled state before using PR
statistics or assuming a missing count has a lower bound.

# Rollback / revisit trigger

Revisit if GitHub changes the metadata flag or exposes reliable independent
counts. To revert, restore the two requests and remove the disabled state
from the API, dashboard and documentation together.
