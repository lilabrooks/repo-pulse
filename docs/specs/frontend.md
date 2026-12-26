---
type: Spec
title: Repo Pulse frontend
description: Behavior contract for the static dashboard served at /.
tags: [frontend, dashboard, static]
timestamp: 2026-07-09T00:00:00Z
owner: Lila Brooks
deciders: [Lila Brooks]
---

# Purpose

The dashboard is hand-written static HTML/CSS/JS under `static/`, served by the backend. No build step, no Node toolchain, no external assets. It consumes only the API in `docs/specs/api.md`.

# Behavior

- A single form accepts a repository as bare `owner/repo`, `github.com/owner/repo`, or a full `https://github.com/owner/repo[/...]` URL. Client-side parsing strips the scheme, a leading `www.`, any `github.com` host, a trailing `.git`, and any path/query/fragment beyond `owner/repo`, then fetches `GET /api/repo/{owner}/{repo}` with both segments URL-encoded. A non-GitHub host (e.g. `example.com/a/b`) is rejected with a clear message rather than mis-parsed, since repository data comes from the GitHub REST API only. Fewer than two segments is rejected as `owner/repo`.
- States: idle (form only), loading (status line), error (recovery panel), rendered (dashboard visible). A new lookup clears the prior error and hides old results.
- Display the API `detail` as text in an accessible status region. Every repository 404 gets the same correction steps and an **Edit repository** action that focuses and selects the input. Do not distinguish missing from non-public repositories.
- Use the API error code and HTTP status for recovery actions. Link to [GitHub Status](https://www.githubstatus.com/) for service failures and timeouts. Keep token and rate-limit guidance distinct. A failure to reach the local backend gets a `make run` hint. Never retry automatically.
- Rendered view: a pulse banner colored by verdict (`active` green, `quiet` amber, `dormant` red, `archived` gray) with the verdict reasons, stat cards (stars, forks, watchers, open issues, open PRs, commits in 30 days, latest release or "none", license or "none detected"), and a link to the repository on GitHub.
- Dark and light color schemes follow `prefers-color-scheme`.

# Verification

- Automated: backend tests assert `/` serves the form and script hooks, and that `/static/app.js` and `/static/style.css` respond 200 (`make test`).
- Manual: JavaScript behavior has no automated harness (no Node toolchain, per goal constraints). The check is: `make run`, open `http://localhost:8000`, query a real repository, and confirm the rendered states — recorded in `docs/log.md` when performed.
