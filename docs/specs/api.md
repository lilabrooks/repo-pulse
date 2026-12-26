---
type: Spec
title: Repo Pulse API
description: JSON API contract served by the Repo Pulse backend.
tags: [api, contract, backend]
timestamp: 2026-07-09T00:00:00Z
owner: Lila Brooks
deciders: [Lila Brooks]
---

# Purpose

The backend exposes a small JSON API consumed by the static dashboard. This spec is the contract; the frontend and tests depend on it.

# Endpoints

## GET /api/health

Liveness check. Always returns HTTP 200 with:

```json
{"status": "ok"}
```

## GET /api/repo/{owner}/{repo}

Fetches the repository from the GitHub REST API v3 and returns a normalized summary:

```json
{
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
  "issues": {"open_issues": 8, "open_prs": 4},
  "release": {"tag": "v1.2.3", "name": "One point two three", "published_at": "2026-06-30T12:00:00Z"},
  "activity": {"commits_last_30d": 3, "last_push": "2026-07-07T09:00:00Z"},
  "pulse": {"verdict": "active", "reasons": ["last push 2 day(s) ago", "3 commit(s) in the last 30 days"]}
}
```

Contract notes:

- `watchers` is GitHub's `subscribers_count` (true watchers, not stargazers).
- GitHub's `open_issues_count` includes PRs; `open_issues` here subtracts open PRs (floor 0). Open PRs are counted with the `per_page=1` Link-header technique, not the search API.
- `release` is `null` when the repository has no releases.
- `commits_last_30d` counts commits on the default branch in the last 30 days, capped at 100; empty repositories count 0.
- `pulse.verdict` is one of `active` (push within 7 days), `quiet` (within 90), `dormant` (older or never), `archived` (overrides all).

Errors:

- Unknown repository, private or internal repository, or missing or inconsistent visibility fields -> HTTP 404, `{"detail": "repository not found"}`.
- Invalid `GITHUB_TOKEN` (GitHub 401) -> HTTP 502. Tell the operator to replace or remove the token in `.env` or the shell environment and restart with `make run`.
- Rate limits on any upstream call -> HTTP 503. A 403 or 429 with zero remaining requests signals an exhausted primary quota. Suggest setting `GITHUB_TOKEN` and restarting only for anonymous primary exhaustion.
- A secondary-limit message on 403 or 429, a 429 without a depleted quota, or a 403 with `Retry-After` and no depleted quota -> HTTP 503 with wait guidance. An unrelated 403 alone does not indicate throttling.
- Show a positive `Retry-After` in seconds. When the primary quota is exhausted, show a future `X-RateLimit-Reset` timestamp in UTC. If both apply, wait for the later time. Without usable timing, wait at least one minute for secondary limits or retry later for primary exhaustion.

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
| Other transport error reaching GitHub | 502 | `github_connection` | Check the network connection to `api.github.com` and try again. |
| Unexpected HTTP response or invalid JSON | 502 | `github_response` | Verify the public repository URL and try again. |

Never include token values, exception text or raw upstream error bodies.
The app does not automatically retry. See [ADR 0005](../adr/0005-github-recovery-guidance.md)
and [ADR 0007](../adr/0007-repository-error-recovery.md).

## GET /

Serves the dashboard `static/index.html`. Static assets are mounted under `/static/`.

# Caching and rate limits

On a cache miss, require GitHub repository metadata with both `visibility: "public"` and `private: false` before fetching pull requests, releases or commits, even with an authenticated request. Reject other responses using the generic 404 above. Cached public summaries can remain available until expiry if visibility changes. See [ADR 0006](../adr/0006-public-repository-visibility.md).

Successful summaries are cached in process memory for 300 seconds per `owner/repo` (ADR 0002), so repeated queries cost zero GitHub calls and responses may be up to 5 minutes stale. Errors are never cached. An optional `GITHUB_TOKEN` environment variable (see `.env.example`) raises the upstream rate limit; it is attached as a Bearer header and must never appear in tracked files.

# Testability

All GitHub access flows through `app.github.make_client()`, so tests inject an `httpx.MockTransport` and the suite runs with no network.
