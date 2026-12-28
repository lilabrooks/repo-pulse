---
type: ADR
title: Respect GitHub service retry delays across tabs
description: Enforce explicit service waits for the affected operation without extending GitHub rate limits.
tags: [adr, github, recovery, api]
timestamp: 2026-12-27T04:31:44Z
status: accepted
---

# Status

Accepted at Lila Brooks's direction on 2026-12-26. The implementation
shipped in [PR #37](https://github.com/lilabrooks/repo-pulse/pull/37).

# Context

A page reload or a second tab could repeat a GitHub request immediately
after a 5xx response with a positive `Retry-After`. The server already
protects shared quotas under [ADR 0011](0011-recovery-policy.md). A
service delay applies to the failed operation and does not signal a quota
problem.

# Decision

Keep process-local, thread-safe service deadlines using elapsed time.
Separate token verification, each repository summary and each optional
section. Use case-insensitive repository keys. Store only safe operation
identifiers and deadlines. Respect the longest concurrent deadline and
reclaim expired state. Never persist credentials or response bodies.

Record only positive, supported GitHub 5xx delays. Preserve the initial
[partial summary](0018-partial-merge-samples.md) when the closed PR list
fails. After a cache miss, reject an early retry of the affected operation
with HTTP 502, `github_unavailable`, and the remaining seconds rounded up
in both the body and `Retry-After`. Never extend a wait on a local rejection.

For a known repository name, reject the retry without contacting GitHub.
For an unfamiliar name, the server may need to follow a redirect and
verify public metadata first. If the verified name has an active wait
for that operation, stop before fetching related data and apply the
same deadline to both names. See [ADR 0021](0021-verified-rename-waits.md).

Unrelated operations, valid cache hits, local status and
anonymous verification remain available on the server. Keep quota guards
and the browser's existing manual retry and page lock rules intact.

# Alternatives considered

A browser timer disappears on reload. A global service lock would prevent
unrelated lookups. Persisting failed results could retain stale repository
information and would conflict with the public visibility policy.

# Consequences

Tabs using one process share deadlines. A restart clears them. An early
repeat of a partial summary cannot redisplay the old data because the
server never caches it. Once the wait expires, the user can retry manually.
A service failure without a usable delay imposes no new deadline.

When both waits apply, the server reports the service delay first.
Once it expires, a remaining [shared rate limit](0011-recovery-policy.md)
still blocks the request with HTTP 503. A local refusal does not count
as another failed retry.

# Rollback / revisit trigger

Revisit if GitHub changes its retry semantics or the dashboard uses
multiple processes. To revert, remove the server service guard, retain
the browser wait and update the specs and tests together.
