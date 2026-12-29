---
type: ADR
title: Compare closed pull requests by author type
description: Show bot and unknown PR counts alongside a separate merge comparison for user accounts.
tags: [adr, analytics, api, github]
timestamp: 2026-12-29T01:44:57Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-28. The implementation shipped in
[PR #51](https://github.com/lilabrooks/repo-pulse/pull/51).

[ADR 0027](0027-conditional-pr-comparison.md) supersedes only the rule
for when the dashboard displays both columns. The API and calculation
rules below remain in force.

# Context

Automated updates can dominate a page of closed pull requests. A short
overall median can hide much longer waits for other PRs. Removing bot
PRs from the existing measure would change its meaning for API clients.

# Decision

Keep the headline and all existing [closed PR metrics](0012-maintenance-analytics.md).
For each available sample, including an empty one, add
`pull_requests.author_breakdown` with these aggregate fields.

- Count eligible PRs by the opening account's `user.type`. Use `bot_prs`
  for `Bot`, `user_prs` for `User` and `unknown_prs` for all other values,
  including absent or malformed author data. Count each PR once, including
  those closed without merging.
- Use only merged PRs opened by `User` accounts for `user_merged` and
  `user_median_merge_seconds`. Return a null median if none merged.
  Calculate the user-account merge percentage over `user_prs` in the UI.
  Show no percentage for an empty group.
- Compare the counts, denominators and medians side by side. Explain that
  an account marked User can still run automation. Flag a one-merge median
  as limited evidence. Never claim to identify human authors.

Reuse the existing page of up to 50 rows in update order. Apply the same
[date filters](0014-analytics-evidence.md) and
[inverted merge exclusions](0018-partial-merge-samples.md) before counting.
Keep the disabled and failed sample responses unchanged. Store no author
identities. Keep request costs, caching, visibility, retry rules and the
pulse verdict unchanged.

# Alternatives considered

Guessing from login names would misclassify accounts. Treating missing
authors as users would overstate the evidence. Fetching more pages or
looking up individual accounts would spend more quota.

# Consequences

Clients that validate a closed schema must allow the new field. User
counts can be small or zero even on a busy project. The comparison
describes the same sampled PRs and cannot predict the outcome of a
new contribution.

# Rollback / revisit trigger

Revisit if GitHub changes author types or the comparison misleads
readers. Remove the breakdown, its display, schema and related tests
together while preserving the original summary.
