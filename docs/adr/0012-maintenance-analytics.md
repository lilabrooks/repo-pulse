---
type: ADR
title: Add bounded repository maintenance analytics
description: Reuse summary data and sample up to 50 recently updated closed pull requests.
tags: [adr, api, frontend, github]
timestamp: 2026-12-27T02:37:16Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26. The implementation shipped in
[PR #23](https://github.com/lilabrooks/repo-pulse/pull/23).

For v2.0.0, [ADR 0017](0017-disabled-pull-requests.md) covers repositories
that disable PRs. [ADR 0018](0018-partial-merge-samples.md) defines a
narrow exception to the summary failure rule for the closed PR sample.

# Context

A recent push says little about how often contributors work on the default
branch or how quickly changes merge. The existing 100-commit cap also
makes a busy month look like exactly 100 commits. Anonymous quota is limited.

# Decision

Extend the [summary API](../specs/api.md) with aggregates. Keep the pulse
verdict based on push recency and archival. Reuse the current commit page
for 30 rolling 24-hour buckets and linked user counts. Mark
truncation, disclose bots and unlinked authors and omit identities. Reuse
publication time for release age and order the one-row open PR request
by oldest update for the longest inactivity.

Add one [closed pull request list](https://docs.github.com/en/rest/pulls/pulls#list-pull-requests)
sorted by most recent update, limited to 50. Report sample size, merged
and unmerged counts and median creation-to-merge time among merges.
Use the existing public visibility gate, cache, cooldown, redirect and
error handling. No additional persistence, automatic retries or
individual PR requests.

# Alternatives considered

Full history scans cost unpredictable quota. Individual review timestamps
require more calls. A composite score would assign arbitrary weights to
different maintenance practices.

# Consequences

A fresh summary normally costs five requests plus redirects. With
[PRs disabled](0017-disabled-pull-requests.md), it takes three. A
[temporary closed PR failure](0018-partial-merge-samples.md) preserves
the other results. Other failures follow the usual recovery flow.
A truncated sample cannot establish the full activity pattern. The
linked commit author count excludes bots and unknown accounts. Overall
PR metrics include all author types. [ADR 0024](0024-pr-author-breakdown.md)
defines the comparison with PRs opened by user accounts. Draft time counts
toward time to merge, and an old PR may reenter the sample after an update.

# Rollback / revisit trigger

If the extra request causes frequent quota or latency problems, revisit
on-demand loading. To revert, remove the extra list request and derived
fields together with their dashboard sections and restore the prior
contract and request-count tests.
