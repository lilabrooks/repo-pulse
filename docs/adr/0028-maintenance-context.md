---
type: ADR
title: Explain quick issue closures and clustered release dates
description: Add seven-day closure reason counts and observed UTC release dates to the existing aggregates.
tags: [adr, analytics, api, frontend]
timestamp: 2026-12-29T04:49:38Z
status: proposed
---

# Status

Proposed for owner review.

# Context

On 30 public projects, 196 of the 536 sampled issues closed within a
week were marked duplicate or not planned. Publications for different
versions on the same day also produced intervals measured in minutes.
People evaluating a dependency need the context behind those durations.
Keep the bounded, optional requests in [ADR 0013](0013-optional-maintenance-details.md)
and the coverage rules in [ADR 0014](0014-analytics-evidence.md).

# Decision

Extend the two successful [maintenance responses](../specs/api.md) in place.
Keep all existing keys, filters, medians, visibility checks, cache lifetimes
and request limits. Keep the verdict and author comparison independent.

- For exactly the issues counted by `closed_within_7d`, return
  `closed_within_7d_reasons` with counts for `completed`, `not_planned`,
  `duplicate` and `unknown`. Classify absent, malformed or unrecognized
  GitHub `state_reason` values as unknown. Include four zero counts for
  disabled or empty samples. The sum equals the existing count.
- Return `release_days_last_year` as the number of distinct UTC calendar
  dates in the same stable publication window as `releases_last_year`.
  Report zero for no observations. Preserve partial coverage and lower bounds.
  A date may combine unrelated versions or split a batch at midnight.

Keep raw records, account identities and individual issue reasons out of the
response. Render optional context only when consistent with the existing
counts. If it is unavailable, keep independently valid results usable.

# Alternatives considered

The existing totals cannot tell the browser which events shared a date or
why an issue closed. Sending individual records would disclose unnecessary
data. Expanding the sample or inspecting each issue would spend more quota.
Replacing publication gaps with day gaps would change the existing metric.

# Consequences

Strict clients must allow the additive keys. The API reference, examples,
offline tests and frontend must agree on the two populations. GitHub closure
labels alone cannot establish that a bug was fixed or when a reply arrived.

# Rollback / revisit trigger

Revisit if GitHub changes reason semantics or users mistake publication
dates for independent release cycles. To roll back, remove the supplemental
display, fields, schema examples and tests together. No migration is needed.
