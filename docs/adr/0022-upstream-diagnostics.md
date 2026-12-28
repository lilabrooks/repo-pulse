---
type: ADR
title: Distinguish certificate and legal access failures
description: Give safe remedies for failed TLS verification and upstream HTTP 451.
tags: [adr, api, github, recovery]
timestamp: 2026-12-28T06:57:58Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-28. The implementation shipped in
[PR #45](https://github.com/lilabrooks/repo-pulse/pull/45).

# Context

Checking connectivity alone cannot repair certificate trust. Retrying an
HTTP 451 response cannot resolve a legal restriction. Neither response
establishes whether the requested repository exists or is public.

# Decision

Extend [ADR 0007](0007-repository-error-recovery.md) with two HTTP 502
codes for lookups, optional sections and token verification.

- Use `github_certificate` for a certificate verification exception in
  the connection failure chain. Check the system clock and trusted
  certificate authorities. Always keep TLS verification enabled.
- Use `github_restricted` for upstream [HTTP 451](https://www.rfc-editor.org/rfc/rfc7725#section-3).
  Explain the restriction without attributing it to GitHub or identifying
  a repository. Suggest checking access policy with an administrator.
  Omit the retry action.

A certificate failure on the closed PR request is still a connection
failure under [ADR 0018](0018-partial-merge-samples.md). Preserve the
uncached summary and use `github_certificate` in `pull_requests.error`.
A 451 blocks the lookup. Invalid redirect encodings and undecodable
responses follow the existing `github_response` path. Never relay
upstream messages, certificate details or redirect destinations.

# Alternatives considered

Matching exception text depends on platform-specific wording. Generic
network advice misses the trust issue. Treating a restriction as a
permission failure could encourage unnecessary token changes.

# Consequences

Clients that enumerate error codes need to handle two additional values
and one new partial result. Unknown connection causes retain generic
advice. Keep the API, browser guidance and examples synchronized.

# Rollback / revisit trigger

Revisit if transport changes obscure verification failures or GitHub
provides a more precise signal. To roll back, restore generic connection
and unexpected-response codes and update clients and documentation
together. Preserve TLS checks and the public-only visibility rule.
