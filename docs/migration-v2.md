---
type: Guide
title: Upgrade Repo Pulse from v1.0.0 to v2.0.0
description: Update dashboard and API clients for uncertain counts, verdicts and structured errors.
tags: [migration, api, dashboard]
timestamp: 2026-12-27T04:07:41Z
---

# Upgrade Repo Pulse from v1.0.0 to v2.0.0

**Dashboard users** can [upgrade and reload](#upgrade-and-verify) without
migrating stored data. **API clients** should update their response handling
first. The route `GET /api/repo/{owner}/{repo}` stays the same, but a successful
response can now contain unavailable counts. The v1 dashboard can mistake
these for a connection failure.

## Update summary handling

| Field | [v1.0.0](https://github.com/lilabrooks/repo-pulse/blob/v1.0.0/docs/specs/api.md) | [v2.0.0](specs/api.md) |
| --- | --- | --- |
| `issues.open_prs` | Integer | If GitHub indicates another page but omits the last page, expect `null` and display `open_prs_min` as a lower bound. |
| `issues.open_issues` | Integer, floored at zero | Display `null` as unavailable when the PR total is uncertain or exceeds the combined issue and PR count. Preserve an exact zero. |
| `pulse.verdict` | `active`, `quiet`, `dormant`, `archived` | Also accept `unknown` for a future push. Archival still takes precedence. |

Allow additional fields such as `fetched_at` and `pull_requests`. A fresh
summary normally uses five GitHub requests, up from four. Fetch optional
[maintenance details](../README.md#explore-maintenance-details) on demand.

For example, this `issues` object means at least two PRs are open.

```json
{"open_issues": null, "open_prs": null, "open_prs_min": 2, "longest_inactivity_days": 28}
```

In Python, format each count independently. Exact counts and repositories
with pull requests disabled omit `open_prs_min`.

```python
def count_labels(issues):
    opened = issues["open_issues"]
    prs = issues["open_prs"]
    lower = issues.get("open_prs_min")
    pr_label = "Unavailable" if lower is None else f"At least {lower}"
    return (
        "Unavailable" if opened is None else str(opened),
        pr_label if prs is None else str(prs),
    )
```

Before reading merge statistics, check `pull_requests`. If `enabled` is
false, show **Disabled**. If `error` is present, keep the other cards and
offer a manual refresh after any `retry_after_seconds` delay. Both states
can appear in a 200 response. See the [response variants](specs/api.md#maintenance-analytics).

## Update error handling

Keep displaying `detail` as plain text. Use the HTTP status and optional
`code` to choose the remedy. The repository 404 still returns exactly
`{"detail":"repository not found"}` for missing and non-public repositories.

- **502** previously signaled a rejected token. Prompt for a server-side
  token fix only for `invalid_token`. An anonymous request may return
  `authentication_required`. GitHub outages, connection failures and
  unusable responses also use 502 with [distinct codes](specs/api.md#access-and-upstream-failures).
- **503** now distinguishes `primary_rate_limit` from `secondary_rate_limit`.
  Honor `retry_after_seconds` or the matching `Retry-After` header when
  present. With no primary deadline, wait at least one minute. If `stop`
  is true, investigate other GitHub traffic before retrying manually,
  even after an address change. The server shares waits across tabs.
- Handle **400** for invalid repository input, **403** for denied access
  and **504** for GitHub timeouts. Follow the [recovery instructions](../README.md#error-recovery).

To check a server-side token, send `POST /api/auth/verify` with the header
`X-Repo-Pulse: verify`. Omit the body, query string and Authorization
header. A status of `anonymous` means no token is configured. A status of
`verified` confirms GitHub accepted the token. Repository permissions can
still vary.

## Upgrade and verify

1. Stop the old server with **Ctrl+C**. Download the v2.0.0 source
   from [GitHub Releases](https://github.com/lilabrooks/repo-pulse/releases)
   and unpack it in a new directory. From that directory, run
   `make test` and then `make run` with Python 3.12+. The Makefile installs
   the updated dependencies. Keep any optional `GITHUB_TOKEN` on the server.
2. Reload [the dashboard](http://localhost:8000) in every open tab to pick up
   the matching client. Check `psf/requests` and confirm the summary appears.
3. In a second terminal, run `curl http://localhost:8000/api/health` and
   expect `{"status":"ok"}`. Check for version `2.0.0` in the
   [interactive API docs](http://localhost:8000/docs).
4. Test your client with the example above, then with `open_issues: null`
   and `open_prs: 4` without a lower bound. The second case should show
   **Unavailable** and **4** while keeping the rest of the summary visible.
