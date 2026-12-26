---
type: ADR
title: GitHub API recovery guidance
description: Give local operators distinct remedies for rejected credentials, exhausted quotas and secondary throttling.
tags: [adr, github, rate-limit]
timestamp: 2026-12-26T21:48:30Z
status: accepted
---

# Status

Accepted by Lila Brooks on 2026-12-26.

# Context

The dashboard displays the API's detail field. GitHub can throttle requests while
the primary quota still has requests left. Those failures previously surfaced as
HTTP 500. Suggesting a token also confused users who had already configured one.

# Decision

Keep the HTTP 502 and 503 responses in the API spec. Display the API detail as
plain text in the [recovery panel](0007-repository-error-recovery.md). For a rejected token, explain how to replace or remove it and restart
the server. For exhausted primary quotas, suggest a token only for anonymous
requests. For secondary throttling, explain how long to wait. Use GitHub's retry
and reset headers when valid and give a safe fallback when timing is unavailable.
Classify errors in the GitHub client and format operator guidance in FastAPI.
Keep credentials and raw upstream error bodies out of responses. Never retry
automatically. Leave the optional token and cache policy in ADR 0002 intact.

# Alternatives considered

- Classifying every forbidden response as throttling would mislabel access failures.
- Computing retry policy in the browser would leave API clients without guidance.
  Under [ADR 0010](0010-guided-recovery.md), FastAPI supplies the wait duration
  and the browser displays a countdown and local deadline.
- Automatic retries could spend more quota and hold a request open for minutes.

# Consequences

The client must distinguish secondary throttling from unrelated forbidden
responses. Offline tests must check the actual remedies, timing and token
presence. GitHub's [rate limit documentation](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api#exceeding-the-rate-limit)
defines the signals and waiting periods.

# Rollback / revisit trigger

Revisit if GitHub changes those signals or the app becomes multi-user. Revert
the classifier and guidance together with the related tests and API spec if
they misdirect users or disclose credentials.
