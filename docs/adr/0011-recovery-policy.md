---
type: ADR
title: Enforce GitHub cooldowns and validate recovery inputs
description: Protect manual retries across pages and keep recovery advice specific to validated requests and responses.
tags: [adr, api, frontend, security]
timestamp: 2026-12-26T23:33:07Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26. This extends [ADR 0010](0010-guided-recovery.md).
The implementation shipped in [PR #17](https://github.com/lilabrooks/repo-pulse/pull/17)
for cooldowns, [PR #18](https://github.com/lilabrooks/repo-pulse/pull/18) for
validation and [PR #19](https://github.com/lilabrooks/repo-pulse/pull/19) for diagnostics.

# Context

Reloading a page loses its countdown. A late response can be discarded after
an edit, and repeated throttles can contradict the displayed retry advice.
Unsafe repository names, incomplete summaries and ambiguous denials can also
send the user toward the wrong remedy.

# Decision

- FastAPI owns one process-local, thread-safe cooldown for the local
  dashboard's GitHub requests. Keep only timing and safe classification
  metadata. Never store credentials or raw GitHub responses in this state.
  Reuse the existing 503 contract for blocked attempts and round remaining
  seconds up. Cached summaries and local configuration checks can still work.
- Respect the longest applicable upstream deadline. Keep the one-minute
  secondary fallback. On consecutive secondary failures, at least double
  the preceding secondary delay up to a 15-minute local cap. After three
  manual retries fail, tell the user to stop and investigate. Never shorten
  a GitHub deadline.
  Reset after a fresh successful operation or 15 idle minutes after the
  cooldown, never on a cache hit. No usable primary timing means manual guidance only.
- Preserve manual retries, explicit token verification and the page lock.
  Keep shared waits even if a result is stale. A reload can ask the backend
  again but cannot spend quota during an active wait. Restart clears memory.
- Validate repository segments before cache or HTTP access. Use a safe 400
  for invalid input. Preserve the exact public-only 404. Reject unusable
  summaries before caching and reuse the unexpected-response error. Keep
  network, response and display failures distinguishable.
- Follow only bounded HTTPS redirects to trusted GitHub API resources.
  Use recognized permission and SSO signals for safe advice. Keep raw
  headers, URLs supplied by errors, credentials and identity out of messages.
  Preserve uncertainty about ambiguous authentication and timeout failures.

# Alternatives considered

Browser-only backoff loses state across reloads and tabs. Persistent storage
would exceed the local application's scope. Blind redirects and copying
upstream messages could expose credentials or direct users to untrusted sites.

# Consequences

A shared rate limit can delay independent operations, including
[token verification](0010-guided-recovery.md). The server reports HTTP 503
and the remaining wait unless a [service delay](0019-service-retry-deadlines.md)
for that operation applies first. A shared rate limit blocks GitHub
requests locally. A service delay also blocks retries locally for known
repository names. An unfamiliar name may require a redirect and a public
metadata check before the server can match it to an existing service
delay. See [ADR 0021](0021-verified-rename-waits.md).
Verification without a configured token still returns anonymous status
locally. The cooldown cannot coordinate multiple processes or other applications.
Clients should use the returned wait and offer an explicit next action.
Cover these cases in offline API tests and Chromium with controlled upstream responses.

# Rollback / revisit trigger

Revisit before multi-user hosting or a change in GitHub's retry or redirect
semantics. If legitimate lookups become blocked, revert the affected policy
and its UI together while retaining input validation, safe errors, manual
retries and the public-only visibility check.
