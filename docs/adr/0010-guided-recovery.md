---
type: ADR
title: Guide recovery with structured errors and credential checks
description: Give the local dashboard explicit error categories, retry timing and a safe way to verify a configured personal token.
tags: [api, frontend, security, testing]
timestamp: 2026-12-26T22:45:52Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26. This extends
[ADR 0005](0005-github-recovery-guidance.md) and
[ADR 0007](0007-repository-error-recovery.md).

# Context

The dashboard inferred rejected credentials and throttling from gateway status
codes. A malformed token could fail before an HTTP request and a 401 without
credentials blamed a token that was never sent. Users also had to convert UTC
deadlines and guess whether a restart picked up new credentials.

# Decision

- Keep the existing HTTP statuses and human-readable detail. Add explicit
  codes for invalid tokens, anonymous authentication failures and both kinds
  of throttling. Preserve the exact public-only 404 response.
- FastAPI chooses the wait duration from GitHub headers and fallback policy.
  The browser displays the remaining time and local deadline and allows only
  manual retries. The display timer never sends a request.
- Expose only configuration state on page load. On explicit verification,
  use the server's configured personal token to check GitHub's authenticated
  user endpoint. Accept no credentials from the browser. Never return identity,
  token values, exception text or raw response bodies.
- **[Playwright](../../requirements-browser.txt)** tests the real dashboard
  in Chromium against local FastAPI with GitHub mocked. Keep these
  dependencies separate from the application and run the browser suite in CI.

# Alternatives considered

Parsing the error prose would make behavior depend on wording. A token form
would move secrets into the browser. Automatic retries could aggravate limits.
Static markup tests miss failures in JavaScript and timers.

# Consequences

The server controls when clients can retry. With a well-formed token,
verification makes one GitHub API call unless a wait applies. The server
checks for a [verification service delay](0019-service-retry-deadlines.md)
(HTTP 502) before a [shared rate limit](0011-recovery-policy.md) (HTTP 503).
It reports any remaining wait without contacting GitHub.
Successful verification confirms that GitHub
accepted the token. It does not establish access to any specific repository.

Browser tests need a separate installation and maintenance of the browser
and Python driver.

# Rollback / revisit trigger

Revisit if the app becomes shared, credential types change or GitHub changes
its API. Remove the verification endpoint and control together if needed.
Keep text guidance, safe error handling and manual retries if timing is unavailable.
