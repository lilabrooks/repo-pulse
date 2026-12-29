---
type: ADR
title: Show the PR author comparison only for distinct nonempty groups
description: Use one summary when user accounts opened all or none of the sampled PRs.
tags: [adr, analytics, frontend]
timestamp: 2026-12-29T04:28:12Z
status: accepted
---

# Status

Approved by Lila Brooks on 2026-12-28. This supersedes only the
unconditional side-by-side display rule in [ADR 0024](0024-pr-author-breakdown.md).

# Context

In a ten-repository review, eight of the nine available PR samples
contained only PRs from user accounts. Two identical columns made
those summaries harder to scan. In the other sample, psf/requests,
user accounts opened four of eleven merged PRs and the two medians
differed substantially.

# Decision

For a validated, nonempty sample compare the groups side by side only
when `0 < user_prs < sample_size`. This includes samples with unknown
author types, even if both medians round to the same value. A nonempty
user group with no merges still shows its denominator and zero merges.

When all PRs came from user accounts, show one overall result and put
the explanation about user accounts and automation under **How PRs are
counted**. When no opening account was classified as User, show the
same overall result with a visible explanation. Keep unknown types
distinct from bots. Preserve sample dates, denominators, limited-evidence
warnings, empty states and error handling.

# Alternatives considered

Always showing both groups repeats identical evidence or adds an empty
column. Comparing percentages or rounded durations could hide different
groups that happen to have the same outcomes.

# Consequences

The [dashboard](../specs/frontend.md) has two presentations for the same
aggregates. Tests must cover transitions between them. The API, account
classification, calculations and GitHub request budget are unchanged.

# Rollback / revisit trigger

Revisit if readers mistake the overall result for a user-only estimate.
The frontend can restore the prior columns with matching browser tests
and documentation, without migrating any data.
