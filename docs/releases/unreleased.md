---
type: Release
title: Unreleased changes since Repo Pulse v2.0.0
description: Recovery, maintenance data and API changes on main since v2.0.0.
tags: [release, api, dashboard]
timestamp: 2026-12-29T01:48:19Z
---

# Unreleased changes since v2.0.0

These changes are on `main`. The API version stays at
`2.0.0` until the next release. For the published version, see the
[v2.0.0 notes](v2.0.0.md).

## What users will see

- Compare merge rates and median times for **All authors** and
  **User accounts**. The dashboard counts bot PRs and PRs with unknown
  author types separately without making extra GitHub requests.
- A GitHub outage can leave most of the summary available. Follow
  **Partial results** to see why closed PRs are missing and how to
  refresh them. A dropped connection, a connection timeout and a slow
  response have different remedies.
- **Service wait** and rate-limit countdowns can run together. Wait for
  both to end. If you see **Stop retrying**, check other GitHub traffic
  before sending another request. Countdown rounding no longer adds
  an extra second. The dashboard never retries automatically.
- **Token invalid** describes the last failed token check. Editing the
  repository keeps verification instructions visible. After replacing a
  token, restart and select **Verify token**. Removing the token clears
  obsolete repair steps when the server reports anonymous access.
- A renamed repository can require a new lookup. The dashboard displays
  the verified public name and keeps results from different names separate.
- Keyboard focus follows the result when verification is temporarily
  disabled. Activity and author-share bars use system colors in forced
  colors mode.

## API changes to check before upgrading

| When | What a client should handle |
| --- | --- |
| The closed PR sample is available | `pull_requests.author_breakdown` adds bot, unknown and user PR counts, the user merge count and the user median in seconds. The median is `null` when no user PRs merged. Disabled and failed samples omit the breakdown. |
| Issues are disabled | `issues.enabled` is `false` and `issues.open_issues` is `null`. Show **Disabled** instead of zero. PR counts are independent. |
| An issue closed before creation | The issue section can still return 200. Exclude the row from the metrics. The optional `inverted` count is already included in `skipped_dates`. |
| A release has a publication date | `release.published_at` uses UTC with a trailing `Z`. Compare instants when interpreting existing values. |
| Only the closed PR connection failed | Check `pull_requests.error` on a partial 200. A disconnect gives `github_connection`. A connection timeout adds `phase: "connect"` to `github_timeout`. Certificate verification failure gives `github_certificate`. |
| Certificate verification fails elsewhere | HTTP 502 with `github_certificate`. Check the system clock and approved certificate authorities. Keep TLS verification enabled. |
| An upstream service returns HTTP 451 | HTTP 502 with `github_restricted`. Check access policy with an administrator. Omit retry prompts. The response makes no claim about repository visibility. |
| A redirect host or compressed body cannot be decoded | HTTP 502 with `github_response`. Check the public URL for a lookup and GitHub Status. |

### Retry timing across tabs

A positive service delay applies to the affected summary, maintenance
section or token check across tabs sharing one server. An early retry
after a cache miss returns HTTP 502 with `github_unavailable` and the
remaining wait. A known name needs no upstream request. An unfamiliar
name can require a redirect and public metadata check before the server
can apply a wait recorded under a verified name.

Rate limits still apply across operations. The server reports a service
wait first, then any remaining rate limit as HTTP 503. Overlapping primary
and secondary limits preserve secondary stop advice and use the later
deadline. When present, `Retry-After` matches `retry_after_seconds`,
including the nested delay on a partial 200.

See the [API reference](../specs/api.md) and [recovery steps](../../README.md#error-recovery).
The running server's `/openapi.json` describes response variants, examples
and the conditions for retry and cache headers.
