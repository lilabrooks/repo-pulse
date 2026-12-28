---
type: ADR
title: Honor service waits across verified repository renames
description: Share operation deadlines between requested and verified public names.
tags: [adr, github, api, recovery]
timestamp: 2026-12-27T05:06:18Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-28. The implementation shipped in
[PR #40](https://github.com/lilabrooks/repo-pulse/pull/40).

# Context

A repository can move. When a user follows the new address, a service
wait recorded only under the old name can allow another upstream request
for the same operation.

# Decision

Extend [ADR 0019](0019-service-retry-deadlines.md) to cover both the
requested name and the canonical name verified by public metadata.
Keep summaries, issue details and release details independent. Check
the requested key before a fetch and the verified key before requesting
related data. Honor the longest applicable deadline without extending
a wait on a local refusal.

Use only names validated under [ADR 0006](0006-public-repository-visibility.md)
and [ADR 0011](0011-recovery-policy.md). A redirect alone never establishes
a public identity. Keep the original cache keys and visibility checks.
Show a changed, verified name as plain text in the affected section
and require an explicit new lookup before displaying that repository's
results.

# Alternatives considered

A shared service lock would delay unrelated requests. A permanent rename
map could become stale and would need its own invalidation policy.

# Consequences

A previously unknown alias may require metadata requests to establish
its identity. Until public metadata succeeds, a service delay can only
be associated with the requested address. A retry must not disclose
private destinations or combine data across names.

# Rollback / revisit trigger

Revisit if rename chains, address reuse or concurrent deployments require
stronger identity tracking. To revert, restore per-requested-name guards
and update the tests, API and frontend guidance together.
