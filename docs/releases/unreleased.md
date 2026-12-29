---
type: Release
title: Repo Pulse v3.0.0 release notes (draft)
description: Token file compatibility, GitHub recovery, pull request analytics and API changes since v2.0.0.
tags: [release, api, dashboard]
timestamp: 2026-12-29T02:32:00Z
---

# Repo Pulse v3.0.0

**Draft.** These changes are on `main`. The API version stays at `2.0.0`
until the release. See the [published v2.0.0 notes](v2.0.0.md).

Repo Pulse now shows how bot activity can affect pull request merge
statistics. It also gives more specific instructions when GitHub is
unavailable and keeps retry deadlines consistent across tabs.

## Before upgrading

**If you use a token file**, keep just one `GITHUB_TOKEN=value` line in
`.env`, with no spaces around `=`. Blank lines and full-line comments
are fine. You can prefix the assignment with `export` and a space or wrap
the value in matching single or double quotes. Use only ASCII letters,
digits and the punctuation `_ . / + = -` in the value. Move other settings,
inline comments and shell expressions out of the file. The launcher no
longer runs shell commands from it.
Invalid settings stop startup with a repair message that omits the input.

You can still export the token in your shell. An absent assignment leaves
that value in place. An explicit blank assignment overrides it and selects
anonymous access. After replacing a token, restart with `make run` and
select **Verify token**. A successful cached lookup cannot verify a token.

**If you use the JSON API**, update strict v2 clients before upgrading.
Two new HTTP 502 codes fall outside the v2.0.0 error enum. Handle unknown
codes using the status and returned `detail`. A 502 alone is insufficient
reason to replace a token or retry automatically.

| Failure | v2.0.0 code | New code and action |
| --- | --- | --- |
| TLS certificate verification failed | `github_connection` | `github_certificate` — check the system clock and trusted authorities. Keep certificate verification enabled. |
| Upstream HTTP 451 | `github_response` | `github_restricted` — check access policy with an administrator. Avoid retries and assumptions about repository visibility. |
| Dropped connection while fetching repository metadata | `github_response` | `github_connection` — check connectivity to api.github.com and try again. |

## Recovering from GitHub errors

- **Token invalid** describes the last failed check. Editing the address
  keeps verification instructions visible. Removing the token clears
  obsolete repair steps when the server reports anonymous access.
- If only the closed PR request fails temporarily, **Partial results**
  lets you keep using the other cards. Leave the tab open until the wait ends.
  The server does not cache this partial summary. Reloading clears the
  cards, and repeating the lookup during the wait can return HTTP 502
  with `github_unavailable` and the remaining delay.
- **Service wait** and rate-limit countdowns can run together. Wait for
  both to end. The page stays locked during the wait. In another tab
  the server applies service waits only to the affected operation.
  Rate limits apply across operations. Expiry never sends a request.
- When GitHub reports a primary reset and a secondary limit together,
  the longer deadline wins. Only the secondary delay drives the next
  backoff. A 10-minute reset and a 75-second secondary delay give an
  initial 10-minute wait. Another 75-second throttle at expiry gives
  2½ minutes. Without a secondary delay, the initial fallback is one
  minute. If **Stop retrying** appears, check other GitHub traffic.
- Renamed repositories can require a new lookup. The dashboard shows
  the verified public name and keeps results from different names separate.
  Keyboard focus follows verification results when the control becomes
  disabled. Activity and author-share bars use system colors in forced
  colors mode.

## Reading the analytics

Compare **All authors** with **User accounts** on the same page of up
to 50 recently updated closed PRs. The dashboard identifies bot and
unknown counts without extra GitHub calls. User accounts can also run
automation. If counts disagree, the dashboard hides the affected merge
figures and keeps independent results available.

| API change | What clients should handle |
| --- | --- |
| Closed PR sample available | `pull_requests.author_breakdown` adds bot, unknown and user PR counts, the user merge count and median seconds. The median is null when no user PRs merged. Disabled and failed samples omit the breakdown. |
| Only the closed PR request fails | A partial 200 can now include `pull_requests.error` of `github_connection` for a disconnect or `github_certificate` for certificate failure. Connection timeouts add `phase: "connect"` to `github_timeout`. |
| Issues disabled | `issues.enabled` is false and `issues.open_issues` is null. Show **Disabled**. PR counts remain independent. |
| An issue closed before creation | The section can return 200 with partial coverage. The optional `inverted` count is included in `skipped_dates`. |
| Dated release | `release.published_at` uses UTC with a trailing `Z`. Compare instants when interpreting older values. |
| Malformed redirect host or undecodable compressed body | HTTP 502 with `github_response`. Check the public repository URL and GitHub Status. |

For a known name, the server rejects an early retry after a cache miss
without contacting GitHub. An unfamiliar name may require a redirect and
public metadata check first. When service and quota waits overlap, the
server reports the service wait first, then any remaining quota wait as
HTTP 503. When present, `Retry-After` matches `retry_after_seconds`,
including the nested delay on a partial 200.

See the [API reference](../specs/api.md) and [recovery steps](../../README.md#error-recovery).
The server's `/openapi.json` includes response variants, examples and
header conditions. The published schemas now reject issue counts for
disabled trackers and activity in disabled issue sections.
