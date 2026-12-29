---
type: Spec
title: Repo Pulse API
description: JSON API contract served by the Repo Pulse backend.
tags: [api, contract, backend]
timestamp: 2026-12-29T04:52:00Z
owner: Lila Brooks
deciders: [Lila Brooks]
---

# Purpose

The backend exposes a small JSON API consumed by the static dashboard. This spec is the contract; the frontend and tests depend on it.

The interactive reference at `/docs` uses the running server's
`/openapi.json`, which reports API version `3.0.0`. The HTTP 502 error
codes now include `github_certificate` and `github_restricted`. Clients
that validate the v2 enum need to update it. For unknown codes, use
the HTTP status and returned `detail` without assuming a token failure
or retrying automatically. See the [v3.0.0 upgrade notes](../releases/v3.0.0.md#before-upgrading)
and [v2.0.0 compatibility notes](../releases/v2.0.0.md#breaking-api-changes).

Under **GET /api/repo/{owner}/{repo}**, compare the three HTTP 200
examples. The `pull_requests` schema distinguishes a sample, a disabled
feature and temporary failures. The response headers describe when to
expect `Retry-After` and `Cache-Control: no-store`. The maintenance endpoint
documents separate issue and release shapes. Error schemas list the
fields that apply to each operation, including credential and retry hints.
The 502 and 503 examples show separate remedies for rejected credentials,
service delays, exhausted quotas and secondary limits. Response examples
abbreviate the human-readable detail. Use the code to select a remedy.

The error schemas distinguish which fields can appear together.
For example, `malformed` belongs only to token errors. A delay on a 502
belongs only to `github_unavailable`. A 403 repository denial cannot
include both a permission hint and mandatory SSO. The secondary limit
requires `attempts`, `stop` and a wait. Primary limits omit both streak
fields. The [offline contract tests](../adr/0023-validate-openapi.md)
check examples, simulated HTTP responses and invalid combinations.

Successful authentication status and verification responses and all
coded errors send `Cache-Control: no-store`. The generic repository
404 omits this header. A summary sends it only for an unavailable
closed PR sample or an inverted merge date.

# Endpoints

## GET /api/health

Liveness check. Always returns HTTP 200 with:

```json
{"status": "ok"}
```

## GET /api/auth/status

With `make run`, the [startup loader](../adr/0025-safe-token-startup.md)
applies the optional file assignment before FastAPI starts. An explicit
blank overrides the shell. An absent assignment preserves it. Invalid
file syntax stops startup with a fixed message. Token validity remains a
separate check.

Return `{"status":"configured"}` when the server has a nonempty `GITHUB_TOKEN`,
or `{"status":"anonymous"}` otherwise. This is a local configuration check.
It never contacts GitHub or asserts that a token is valid.

## POST /api/auth/verify

Send the header `X-Repo-Pulse: verify` with no request body, query string or
Authorization header. The dashboard never accepts a token. Invalid verification
requests return HTTP 400 with code `invalid_verification_request`.
In `/docs`, expand **POST /api/auth/verify**, select **Try it out**, keep
the `X-Repo-Pulse` value set to `verify` and select **Execute**.

Without a token, return `{"status":"anonymous"}` locally. With a well-formed
token, check for a [verification service wait](#github-service-waits)
(HTTP 502), then a [shared rate limit](#shared-github-rate-limits)
(HTTP 503). If either applies, return the remaining delay locally.
Otherwise, make one request to [GitHub's authenticated user endpoint](https://docs.github.com/en/rest/users/users#get-the-authenticated-user).
Return only `{"status":"verified"}` on success. This confirms the personal
token worked for this request, without testing repository permissions.
Use the error codes below for rejected credentials, access failures, throttling
and upstream failures. A verification failure must never imply that a particular
repository is missing. Both auth endpoints use `Cache-Control: no-store` and
return no user or credential data.

## GET /api/repo/{owner}/{repo}

Validate decoded path segments before cache access or GitHub requests.
Each segment must contain 1–255 ASCII letters, digits, underscores or
hyphens. Repository names also allow periods, except for the complete
names `.` and `..`. Return HTTP 400 with code `invalid_repository` and a
safe correction for unusable names, control characters and extra separators.

Fetches the repository from the GitHub REST API v3 and returns a normalized summary:

```json
{
  "fetched_at": "2026-07-09T12:00:00+00:00",
  "repo": {
    "full_name": "octo/hello",
    "description": "A test repository",
    "html_url": "https://github.com/octo/hello",
    "stars": 420,
    "forks": 55,
    "watchers": 17,
    "archived": false,
    "license": "MIT"
  },
  "issues": {"open_issues": 8, "open_prs": 4, "longest_inactivity_days": 28},
  "pull_requests": {
    "sample_size": 12, "merged": 9, "closed_unmerged": 3,
    "median_merge_seconds": 5400, "partial": false, "excluded": 0,
    "first_merge_at": "2026-03-20T12:00:00+00:00",
    "last_merge_at": "2026-07-06T14:00:00+00:00",
    "author_breakdown": {
      "bot_prs": 5, "unknown_prs": 1, "user_prs": 6,
      "user_merged": 3, "user_median_merge_seconds": 86400
    }
  },
  "release": {"tag": "v1.2.3", "name": "One point two three", "published_at": "2026-06-30T12:00:00Z", "age_days": 9},
  "activity": {
    "commits_last_30d": 3, "last_push": "2026-07-07T09:00:00Z",
    "commits_truncated": false, "commits_excluded": 0, "commits_undated": 0,
    "daily_commits": [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,0,0,0,2,0,0],
    "active_days": 2,
    "contributors": {
      "linked_authors": 1, "linked_commits": 2, "top_author_commits": 2,
      "bot_commits": 0, "unlinked_commits": 1
    }
  },
  "pulse": {"verdict": "active", "reasons": ["last push 2 days ago", "3 commits in the last 30 days"]}
}
```

Contract notes:

- `watchers` is GitHub's `subscribers_count` (true watchers, not stargazers).
- When metadata explicitly sets `has_issues: false`, include `enabled: false`
  in `issues` and return `open_issues: null`. PR counts remain independent.
  A missing or true flag leaves the enabled field absent in the summary.
  Reject non-boolean flags with `github_response`.
- GitHub's `open_issues_count` includes PRs. For enabled trackers, subtract the exact open PR count
  to get `open_issues`. If the PR count exceeds the combined total, keep
  the PR count and return `null` for open issues.
- With one open PR per page, use the last page number as the total.
  With no further pages, count the returned rows. If GitHub supplies a
  [next link without a last link](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api),
  return `open_prs: null`, `open_prs_min: 2` and `open_issues: null`.
  Omit `open_prs_min` when the count is exact. An empty first page with
  pagination links or a next link paired with a last page of one gives
  `github_response`.
- `release` is `null` when GitHub reports no latest release. Normalize a
  supplied `published_at` to UTC with a `Z` suffix and colon-separated
  time, using the same instant for `age_days`.
- `commits_last_30d` counts commits on the default branch in the last 30 days, capped at 100; empty repositories count 0.
- Use whole days since the push for `pulse.verdict`. Return `active` for
  0–7 days, `quiet` for 8–90, `dormant` for older or absent pushes and
  `unknown` for a future push. An archived repository always returns `archived`.

### Maintenance analytics

Check `pull_requests` before reading the merge sample.

- **Disabled** — If public metadata has `has_pull_requests: false`, skip
  both PR requests and return `{"enabled":false}` for `pull_requests`.
  The open issue count, PR count and inactivity are null. Omit
  `open_prs_min`. A missing flag defaults to enabled. Other non-boolean
  values give `github_response`. A 404 alone never signals a disabled
  feature. See [ADR 0017](../adr/0017-disabled-pull-requests.md).
- **Temporarily unavailable** — A 5xx, timeout or connection failure
  limited to the closed PR request returns a 200 summary with an
  `error` in place of the sample. Its value is `github_unavailable`,
  `github_timeout`, `github_certificate` or `github_connection`. A timeout while connecting
  adds `"phase":"connect"` inside `pull_requests`. A timeout waiting for
  the response omits that field. A dropped connection returns
  `github_connection` in the sample. A malformed redirect still fails
  the entire lookup with `github_response`. For example, a delayed 5xx
  can return `"pull_requests":{"error":"github_unavailable","retry_after_seconds":35}`
  with a matching `Retry-After` header. Preserve all other results.
  Token, permission, rate-limit and validation failures still block the
  lookup. See [ADR 0018](../adr/0018-partial-merge-samples.md).
- **Available** — Use the sample described below, including its coverage
  and exclusions. A zero sample size differs from both states above.

[ADR 0012](../adr/0012-maintenance-analytics.md) adds one request to the
four existing GitHub requests on a cache miss, before any redirect hops.
The same visibility and cooldown checks govern every request.
Each summary and optional section has its own UTC `fetched_at` time.
Use it as the reference for that sample and preserve it on cache hits.
See [ADR 0014](../adr/0014-analytics-evidence.md).

- Sort the open PR page by ascending update time. Use its first item for
  `issues.longest_inactivity_days` in whole days since the last update.
  With no open PRs, return `null`. Release `age_days` uses whole days since
  publication. Missing or future dates give a `null` age for both measures.
- Fetch up to 50 closed PRs sorted by most recent update. Report the number
  sampled and how many merged or closed without merging. Take the median
  of elapsed seconds from creation to merge among merges only. Without
  merges, return `null` for the median and the earliest and latest merge
  timestamps (`first_merge_at`, `last_merge_at`). Omit future merges and
  merges before creation. Count excluded rows once in `excluded` and
  include `inverted` only for a nonzero count of merges before creation.
  Set `pull_requests.partial`
  if any merges were excluded or GitHub indicates another page.
- Include [`pull_requests.author_breakdown`](../adr/0024-pr-author-breakdown.md)
  on every available sample, even an empty one. Omit it when PRs are
  disabled or the closed PR request fails. After the same date exclusions,
  count each PR once by the opening account's `user.type`, including PRs
  closed without merging. Count `Bot` in `bot_prs`, `User` in `user_prs`
  and missing, malformed or other types in `unknown_prs`. The three counts
  sum to `sample_size`. A User account can run automation.
- For PRs opened by User accounts, report how many merged in `user_merged`
  and the median creation-to-merge time in `user_median_merge_seconds`.
  Return `null` for this median when none merged. Clients can calculate a
  merge percentage from `user_merged / user_prs` only when `user_prs` is
  positive. The overall merge metrics still cover all account types.
- Set `since` and `until` on the commit request. Exclude committer dates
  at or before the start of the 30-day window or after `fetched_at` from
  both activity and participation. Count these rows in `commits_excluded`.
  Keep undated rows from the bounded query in totals and participation
  and report their count in `commits_undated`. The pulse reasons flag
  undated rows. When no eligible commits remain and some were excluded
  or more pages exist, the count describes only the usable rows on this
  page. Report the 30-day total as unavailable in the verdict reasons.
- A next page of commits sets `commits_truncated`. Aggregate committer
  timestamps into 30 rolling 24-hour buckets, oldest first. Count nonempty
  buckets as active days. Missing or out-of-window timestamps leave both
  `daily_commits` and `active_days` as `null`. A truncated sample covers only the fetched page.
- Count distinct linked user accounts by author ID and their commits.
  Report the largest individual count, bot commits and unlinked commits.
  Keep author identities out of responses and cached summaries.

### Errors

- Unknown repository, private or internal repository, or missing or inconsistent visibility fields -> HTTP 404, `{"detail": "repository not found"}`.
- Malformed local token or GitHub 401 with credentials → HTTP 502, `invalid_token`. Set `malformed` to true for a local error (non-ASCII, whitespace or control characters) and false for a rejection by GitHub. Reject malformed tokens before sending a request. Replace or remove the token in `.env` or the shell and restart with `make run`.
- GitHub 401 without credentials → HTTP 502, `authentication_required`. Explain that the request was anonymous.
- Rate limits on any upstream call -> HTTP 503. A 403 or 429 with zero remaining requests signals an exhausted primary quota. Only for anonymous primary exhaustion, suggest setting `GITHUB_TOKEN`, restarting with `make run` and reloading the dashboard.
- A secondary-limit message on 403 or 429, a 429 without a depleted quota, or a 403 with `Retry-After` and no depleted quota -> HTTP 503 with wait guidance. An unrelated 403 alone does not indicate throttling.
- Show a positive `Retry-After` in seconds. When the primary quota is exhausted, show a future `X-RateLimit-Reset` timestamp in UTC. If both apply, wait for the later time. Compare the reset with the response's valid HTTP `Date` when available, otherwise use local UTC. Without usable timing, enforce the initial one-minute wait for secondary limits. For primary exhaustion, advise waiting at least one minute and leave retry manual without returning a deadline.

Both kinds of throttling return a `code` of `primary_rate_limit` or
`secondary_rate_limit` and an `authenticated` boolean indicating whether
the request uses a configured credential. A request blocked locally sends
nothing to GitHub, even when `authenticated` is true. An explicit secondary
message takes precedence even when the primary quota is also exhausted.
For a known delay, include the same positive integer in
`retry_after_seconds` and the HTTP `Retry-After` header.
This also applies to delayed GitHub service failures. Omit both when timing is
unknown. The client never needs to parse a deadline from prose.

### GitHub service waits

A GitHub 5xx with a positive `Retry-After` in seconds starts a wait for
the affected operation in this server process. A repository summary,
each maintenance section and token verification have separate deadlines.
Repository keys ignore case. A delay for the closed PR list applies to
the summary. The original response still includes the available data.

After checking public metadata, apply the deadline to both the requested
and verified repository name for that operation. An unfamiliar alias may
require metadata and redirect requests before the server recognizes an
active wait. Stop before requesting related data. A redirect alone
cannot establish an alias. Cache keys remain independent.
See [ADR 0021](../adr/0021-verified-rename-waits.md).

After a cache miss, an early retry under a known name returns HTTP 502
with `github_unavailable` without contacting GitHub. For example,
ten seconds into a 45-second wait, the response includes
`"retry_after_seconds":35` and `Retry-After: 35`. Round remaining seconds
up. Keep the later of overlapping deadlines. An early attempt never
extends the wait or changes the rate-limit retry count. If both waits
apply, report the service wait first. After it expires, a rate limit
that is still active continues to block requests with HTTP 503.

Other operations remain subject to their own waits and shared rate
limits. Cached answers, local status and anonymous verification need no
upstream call. Without a usable service delay, the server sets no deadline.
Restarting the server clears the waits. Expiry never triggers a request.
See [ADR 0019](../adr/0019-service-retry-deadlines.md).

### Shared GitHub rate limits

The server checks the remaining wait before each outbound GitHub request.
An early attempt returns a 503 with the remaining whole seconds rounded up.
It spends no quota and does not extend the wait. Local status and cached
summaries bypass the guard. Compare overlapping deadlines before rounding
to retain the full later wait. For both quota and service delays, a fresh
600-second wait stays at 600 even if subtracting fractional clock values
introduces a floating-point rounding error. This state lives in one process and clears
on restart. The cooldown and cache use elapsed time including system sleep
on macOS and systems with `CLOCK_BOOTTIME`, with a monotonic fallback elsewhere.

For primary limits, `reset_elapsed` distinguishes a past timestamp from a
missing or unusable one. A positive delay can apply without a known reset.
For secondary limits, `attempts` starts at one and `stop` becomes true after
three unsuccessful manual retries. Double the preceding secondary wait up to 900
seconds, always honoring a longer GitHub delay. Concurrent failures within
the same wait count once. When primary and secondary limits overlap,
return secondary guidance with the longest remaining wait in either arrival
order or when a single response contains both hints. A primary reset
preserves the stop instruction and never enters secondary backoff history.
For example, a 600-second reset and a secondary `Retry-After: 75` give a
600-second wait. Another 75-second throttle at expiry gives 150 seconds.
Without a usable secondary delay, even a reset in 15 seconds leaves the
60-second fallback in force. A failed closed PR request preserves the streak
even though the available summary returns HTTP 200. A successful fresh
operation clears the streak, as do 15 idle minutes after expiry.
A primary-only limit after expiry interrupts the sequence of consecutive
secondary failures.
See [ADR 0011](../adr/0011-recovery-policy.md).

The responses above retain their existing `detail` field. The dashboard adds
the same editing instructions to every repository 404. A missing latest
release and an empty commit history remain valid results.

### Access and upstream failures

For the following failures the API returns a stable `code` alongside a
human-readable `detail`. Clients can distinguish a GitHub service failure
from an invalid token without matching message text.

| Condition | HTTP | Code | Recovery |
| --- | --- | --- | --- |
| GitHub 403 without rate-limit signals | 403 | `access_denied` | Check public access while signed out. With a token, check read permissions or try without it. |
| GitHub 5xx | 502 | `github_unavailable` | Check GitHub Status and retry later. Respect a valid delay in seconds from `Retry-After`. |
| Request to GitHub timed out | 504 | `github_timeout` | Check GitHub Status and try again later. |
| TLS certificate verification failed | 502 | `github_certificate` | Check the clock and trusted authorities. Keep TLS verification on. |
| Upstream HTTP 451 | 502 | `github_restricted` | Check access policy with an administrator. Do not suggest retries or infer repository visibility. |
| Dropped metadata connection or other transport error reaching GitHub | 502 | `github_connection` | Check the network connection to `api.github.com` and try again. |
| Unexpected HTTP response, invalid JSON or unusable summary | 502 | `github_response` | Check GitHub Status, confirm the public repository URL for a lookup and try again. |

The [closed PR exception](#maintenance-analytics) applies only to its
listed connection, timeout and service failures. Certificate verification
failures are a distinct connection error. A 451, undecodable compressed
response or malformed redirect blocks the summary. The latter two return
`github_response`, including on verification. See
[ADR 0022](../adr/0022-upstream-diagnostics.md).
Apply the public visibility check first. Before caching, require usable
repository names, a GitHub HTTPS link matching the returned full name,
nonnegative integer counts and UTF-8 encodable display strings. Require
zoned timestamps with a `T` separator when present. Reject invalid JSON
and incomplete release records. Each sampled closed PR must specify
`merged_at`, with `null` meaning unmerged. A merge requires a valid creation
time. Exclude inverted dates as described above. Validation errors never
populate the cache and a corrected response can succeed on a fresh lookup.

Access denials include `authenticated`. When GitHub explicitly requires SSO
for a credentialed request, return `sso_required: true` and omit the header
URL. Otherwise a credentialed repository denial includes a read `permission`.
Use a single recognized read hint (Metadata, Pull requests, Issues or Contents) from
`X-Accepted-GitHub-Permissions`, falling back to the endpoint hint for other
values. Verification has no repository permission to recommend. Repeated
failed sign-ins are a possible reason for a temporary denial. Check rate
signals first and keep the generic 404 unchanged.

Connection timeouts add `phase: "connect"` to `github_timeout`. Include
network and VPN troubleshooting alongside GitHub Status.

### Repository redirects

Allow up to three redirects per request to a repository name or numeric
repository ID on HTTPS `api.github.com`. Rebuild the request from the trusted
origin and the validated path. Keep original query filters. Validate public
metadata before fetching related resources. Those resources must retain
their endpoint and identify the verified repository by name or ID. Reject
other destinations, loops and excess hops as `github_response`. A redirected
private repository still receives the identical public-only 404.

Never include token values, exception text or raw upstream error bodies.
The app does not automatically retry. See [ADR 0005](../adr/0005-github-recovery-guidance.md),
[ADR 0007](../adr/0007-repository-error-recovery.md) and [ADR 0010](../adr/0010-guided-recovery.md).

## GET /api/maintenance/{owner}/{repo}/{section}

Fetch one optional section. The dashboard requests each independently.
Accept only `issues` and `releases` for the section. Other values return
HTTP 400 with `invalid_section` before any cache or GitHub access.
Use the same repository validation, public visibility check, manual retry
policy and error responses as a summary. On a cache miss, fetch metadata
again even if the summary is cached. After confirming public visibility,
fetch at most one page for the requested section. Each request follows
the same redirect rules as a summary. Return only the verified repository
name and aggregate values. See [ADR 0013](../adr/0013-optional-maintenance-details.md).

Clients that validate a closed set of fields must allow
`closed_within_7d_reasons` on issue responses and `release_days_last_year`
on release responses. Both use the existing sample and cache lifetime.
See [ADR 0028](../adr/0028-maintenance-context.md).

### Issue closure

`GET /api/maintenance/octo/hello/issues`

```json
{
  "full_name": "octo/hello",
  "fetched_at": "2026-07-09T12:02:00+00:00",
  "enabled": true,
  "items_scanned": 36,
  "excluded_prs": 16,
  "sample_size": 20,
  "first_event_at": "2026-04-12T09:00:00+00:00",
  "last_event_at": "2026-07-08T11:00:00+00:00",
  "has_more": false,
  "skipped_dates": 0,
  "closed_within_7d": 12,
  "closed_within_7d_reasons": {
    "completed": 7,
    "not_planned": 3,
    "duplicate": 1,
    "unknown": 1
  },
  "median_close_seconds": 259200,
  "partial": false
}
```

If GitHub reports issues disabled, skip the list request. Return
`enabled: false`, zero counts, null event dates and a null median. Omit
`inverted` and set both `has_more` and `partial` to false. In the summary,
`open_issues` must be null while available PR counts remain independent.

For an enabled tracker, request up to
100 [closed items](https://docs.github.com/en/rest/issues/issues#list-repository-issues)
ordered by most recent update. Exclude every row containing `pull_request`
before counting issues. Report all rows examined in `items_scanned` and
the PR count in `excluded_prs`. Subtract these PRs and `skipped_dates`
from rows examined to get `sample_size`. Use elapsed seconds from creation to closure
to calculate the median and count durations of at most seven days.
An empty sample has no median. A closure need not indicate a fix.

For each eligible issue closed within seven days, including exactly seven,
count the GitHub `state_reason` in `closed_within_7d_reasons`. Keep
`completed`, `not_planned` and `duplicate` distinct. Count missing,
malformed and unrecognized values as `unknown`. These four counts sum
to `closed_within_7d`. Return all four as zero when no closures qualify,
including on a disabled tracker. A completed label alone does not establish
that a fix shipped. These statistics do not measure time to first response.

Exclude issues closed before creation. Count each once in `skipped_dates`
and report that subset in `inverted` only when nonzero. For example, 99
usable closures and one inverted row give `items_scanned: 100`,
`sample_size: 99`, `skipped_dates: 1`, `inverted: 1` and `partial: true`.
Use only eligible rows for the date range, median and seven-day count.
Cache the resulting section for the usual five minutes, including a
partial sample. See [ADR 0020](../adr/0020-issue-and-release-evidence.md).

### Release frequency

`GET /api/maintenance/octo/hello/releases`

```json
{
  "full_name": "octo/hello",
  "fetched_at": "2026-07-09T12:03:00+00:00",
  "sample_size": 9,
  "first_event_at": "2025-11-02T12:00:00+00:00",
  "last_event_at": "2026-06-30T12:00:00+00:00",
  "has_more": false,
  "skipped_dates": 0,
  "releases_last_year": 6,
  "release_days_last_year": 5,
  "median_interval_seconds": 3456000,
  "partial": false
}
```

Read at most 100 [GitHub releases](https://docs.github.com/en/rest/releases/releases#list-releases).
Exclude drafts and prereleases. The sample size counts usable stable
releases across the page. Restrict the count and interval calculation
to publication times within the past 365 days. Sort those times and
take the median of the consecutive gaps in seconds. Fewer than two
qualifying publications yield a null median.

`release_days_last_year` counts distinct UTC calendar dates among the
same publications counted by `releases_last_year`. It is zero when no
publications qualify. Multiple versions published on one UTC date
contribute one day but retain their individual timestamps in the interval
calculation. Partial samples give lower bounds for both counts.

For both sections, `sample_size` counts the usable rows after exclusions.
Return the earliest and latest qualifying timestamps in UTC as
`first_event_at` and `last_event_at`. Use issue closure dates or stable
publication dates within the year. A single event fills both fields.
Without qualifying events both are `null`. Report a next page in
`has_more` and count otherwise eligible records with missing or future
dates in `skipped_dates`.
Mark `partial` if a next page exists or any dates were skipped, including
inverted issue dates. Exclude those rows. A malformed timestamp gives
`github_response`. An incomplete sample can establish only a lower
bound on the total. Calculate medians only within the sample.
A failed section returns its own HTTP error and never enters the cache.

## GET /

Serves the dashboard `static/index.html`. Static assets are mounted under `/static/`.

# Caching and rate limits

On a cache miss, require GitHub repository metadata with both `visibility: "public"` and `private: false` before fetching issues, pull requests, releases or commits, even with an authenticated request. Reject other responses using the generic 404 above. Cached public summaries can remain available until expiry if visibility changes. See [ADR 0006](../adr/0006-public-repository-visibility.md).

Summaries with `pull_requests.error` or `pull_requests.inverted` use
`Cache-Control: no-store`. Overlapping callers still share the result,
but the next manual lookup fetches fresh data. Disabled PRs remain cacheable.
Other successful summaries are cached in process memory for 300 seconds per
case-insensitive `owner/repo` (ADR 0002). Cache each successful maintenance
section separately for 300 seconds using the repository and section.
Preserve the spelling GitHub returns.
Cache hits cost zero GitHub calls and responses may be up to 5 minutes stale.
The lifetime begins when the successful result is stored. A hit preserves
the original `fetched_at` and the deadline. An entry is still usable at
exactly 300 seconds and expires once its age exceeds 300 seconds.
Each cache read or write also removes up
to eight expired entries, oldest first. Always reject an expired entry for
the requested key, even if cleanup has not reached it.

Within one server process, overlapping misses for the same key share one
fetch, including its public visibility check and cooldown accounting.
Other keys can load independently. Waiting callers receive the same result
or error, including any retry guidance. Errors are never cached. A later
manual retry can fetch again once any shared wait ends. Verification and
local status requests stay separate. See [ADR 0015](../adr/0015-concurrent-lookups.md).

An optional `GITHUB_TOKEN` environment variable
(see `.env.example`) raises the upstream rate limit. It is attached as a
Bearer header and must never appear in tracked files.

# Testability

All GitHub access flows through `app.github.make_client()`, so tests inject an `httpx.MockTransport` and the suite runs with no network.
