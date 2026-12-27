---
type: ADR
title: Share concurrent GitHub lookups and reclaim expired cache entries
description: Combine overlapping requests for one cache key and remove expired results in small batches.
tags: [adr, cache, github, concurrency]
timestamp: 2026-12-27T03:36:51Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26. The implementation shipped in
[PR #32](https://github.com/lilabrooks/repo-pulse/pull/32).

# Context

Two tabs can miss the same entry before either lookup finishes. Each
then spends the full GitHub request budget. Reading only the requested
key also leaves expired results in memory as users visit new repositories.

# Decision

Extend [ADR 0002](0002-in-memory-ttl-cache.md) within one server process.
Use the same lowercase cache keys for completed and in-progress lookups.
Keep the summary and [each maintenance section](0013-optional-maintenance-details.md)
independent. On a miss, one caller fetches the result. Overlapping callers
for that key share its outcome. Never hold the cache lock during a network
call or while waiting for another caller.

Cache only successful aggregates with the original observation time.
See [ADR 0018](0018-partial-merge-samples.md) for results that callers
share without storing when the closed PR sample is degraded.
On failure release every waiter and remove the in-progress entry. A later
manual retry starts fresh subject to [service delays](0019-service-retry-deadlines.md)
and [shared rate limits](0011-recovery-policy.md).
The caller doing the work handles public visibility and cooldown accounting
once. Token verification stays independent.

Keep the 300-second lifetime. On each cache read or write, remove up to
eight expired entries in order of storage. Always check the requested
entry separately, even when the batch limit is reached. A hit does not
renew the lifetime. Replacing a value moves it to the newest position.
Eight is a small fixed work budget that lets subsequent traffic drain a
backlog faster than new entries arrive.

# Alternatives considered

A lock around the entire fetch would delay unrelated repositories. A
lock per key without a shared outcome could repeat failed requests for
each waiter. Full scans grow with the cache. A background sweeper would
add a worker and a shutdown lifecycle to a local app.

# Consequences

Two simultaneous cold summary lookups normally cost five GitHub calls
in total. Each requested section still performs its own visibility check.
Waiters occupy synchronous request workers until the fetch finishes.
Cleanup bounds work per operation. It leaves fresh entries intact and
does no work while idle. Memory use still depends on the number of distinct
lookups within the freshness window. Separate processes do not share state.

# Rollback / revisit trigger

Revisit if overlapping callers exhaust request workers or fresh results
consume too much memory. To roll back, restore the independent cache reads
and writes and removal of expired entries only on access to their key.
