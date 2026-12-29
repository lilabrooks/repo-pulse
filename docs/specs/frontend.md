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
- Reject unsafe owner and repository segments locally using the same character and length constraints as the API. Offer **Edit repository** for local input errors and server `invalid_repository` responses. Keep valid GitHub subpage and clone URLs usable.
- A new lookup clears the prior error and hides old results. Discard stale lookup results after edits while retaining shared waits. Use a status region for loading, successful repository name and verdict, step-by-step recovery and the result of token verification.
- Distinguish an unexpected upstream response from a local disconnect or a display error. For an unusable GitHub response, link to GitHub Status and offer a fresh lookup. For a display failure, suggest a page reload.
- For a certificate verification failure, including on the closed PR list,
  check the server clock and approved certificate authorities. Keep TLS
  verification enabled. For upstream HTTP 451, explain the reported legal
  restriction and direct users to their administrator. Hide retry actions
  even inside optional sections. Never infer repository existence or removal.
  See [ADR 0022](../adr/0022-upstream-diagnostics.md).
- For a connection timeout, include network, VPN and firewall checks. For response timeouts, direct the user to GitHub Status. A 403 after repeated sign-in failures can be temporary. Give SSO instructions only when required, use fixed settings links and never advise granting write access. A successful rename displays the public destination.
- Choose the recovery title and numbered instructions from the API error code. Display `detail` as plain text under **API details**. Every repository 404 gets the same correction steps and an **Edit repository** action that focuses and selects the input. Do not distinguish missing from non-public repositories.
- Use the API error code and HTTP status for recovery actions. Link to [GitHub Status](https://www.githubstatus.com/) for service failures and timeouts. Keep token and rate-limit guidance distinct. A failure to reach the local backend gets a `make run` hint. Never retry automatically.
- Show the pulse verdict with reasons. Use green for active, amber for quiet,
  red for dormant and gray for archived. A future push gives an unknown
  verdict unless the repository is archived. Include stars, forks, watchers,
  open issues and PRs, commits in 30 days, the latest stable GitHub release,
  license and a link to the repository on GitHub.
- Dark and light color schemes follow `prefers-color-scheme`. In forced
  colors, use the system text color for commit bars and top author share.

# Maintenance analytics

Show **Pull requests are disabled** when GitHub disables the feature.
Hide PR data and leave issue counts unavailable. If only the closed PR
request fails temporarily, keep the open counts and other cards visible.
Replace merge metrics with **Closed PRs unavailable**, the remedy and
manual **Check pulse** instructions. Show **Partial results** near the
repository form, including in a narrow viewport. Name the missing data
and link to the recovery instructions. Keyboard activation moves focus
there. If GitHub requested a wait, show the same remaining time in both
places. Hide the old notice when the address changes or a new lookup starts.
For a closed PR connection timeout, explain network, VPN and firewall
checks. For a read timeout, direct the user to GitHub Status. Count
merges dated before creation separately from future merges.
See [ADR 0017](../adr/0017-disabled-pull-requests.md) and
[ADR 0018](../adr/0018-partial-merge-samples.md).

Keep push recency and archival as the verdict criteria. Display the latest
release's publication age when available and the longest inactivity among
open PRs. Show the closed PR sample size, merged and unmerged counts and
median time from creation to merge for merged PRs. Explain the update
ordering and distinguish an empty sample from a zero duration.
Show the merged count and closed PR denominator next to the median.
Give the merged percentage, date range of actual merges and any sample
limitations. Explain that elapsed time includes drafts and does not measure
first review time. Mark a median based on one merge as limited evidence.

For each nonempty closed PR sample, compare all authors with the subset
of PRs opened by GitHub user accounts in an accessible table. Show merges
out of eligible closed PRs, the rounded percentage and median time among
merges for each group. Show no percentage for an empty group. Distinguish
no PRs from PRs with no merges. Count bot PRs and PRs with unknown author
type and explain that user accounts can run automation. Keep partial
sample and single-merge warnings visible. Hide the table for empty,
disabled or unavailable samples. See [ADR 0024](../adr/0024-pr-author-breakdown.md).

Check that merged and unmerged counts add up to the sample size, author
groups cover that sample exactly, and user-account counts fit within both
the merged and unmerged totals. A group with any merges needs a nonnegative
median, including zero seconds. A group without merges needs a null median. If only
the author data is inconsistent, hide the comparison and explain why.
If the overall sample is inconsistent, mark closed PRs unavailable and
hide all merge statistics. Keep open PRs, other cards and optional details
available. Do not present a data inconsistency as a GitHub outage.

Show a lower bound for open PRs when the last page is unknown. Explain
why the open issue count is unavailable when PR counts are uncertain
or conflict with the combined total. When `issues.enabled` is false,
show **Disabled** for open issues and keep PR counts independent.
Display the UTC fetch time for the summary and each loaded section.
Retain it when showing cached data.

Show daily commit counts in chronological order with an accessible text
alternative and the number of active days. Suppress an incomplete chart.
When more commits exist, show 100+ and scope contributor statistics to the
sample. Compute the largest author's percentage over linked user commits,
excluding bots and unlinked commits. Explain exclusions and avoid a
percentage when the denominator is zero. See [ADR 0012](../adr/0012-maintenance-analytics.md).
Explain excluded out-of-window commits and included undated rows.
Avoid implying a complete 30-day history when dates are unavailable.

## Optional details

Show development, participation, PR handling and release age as separate
indicators. Keep the activity verdict independent of these measures.
Label a partial closed PR sample. Load issue and release details only on
explicit request, using the repository returned by the summary.

- For issues show the sample size, median time to close and fraction
  closed within seven days. Explain that the list uses update order and
  excludes PRs. Treat disabled tracking, no closed issues and missing dates
  as distinct from a zero median.
  Show how many items were examined and how many were PRs. Qualify the
  percentage as applying to sampled closures and flag a single observation.
  Show the number of closures dated before creation separately from
  missing or future dates. Validate that this count is a positive subset
  of the skipped total when present. Show unavailable metrics when all
  observations were excluded. See [ADR 0020](../adr/0020-issue-and-release-evidence.md).
- For releases show the stable sample size, number published in the past
  365 days and median gap in that window. Explain missing intervals when
  fewer than two releases qualify. Flag incomplete samples and avoid
  presenting a partial count as an exact annual total.
- Show the observed range of closure or publication dates. Distinguish
  additional pages from records skipped for missing or future dates.
  Identify intervals calculated from a partial release sample.
- Keep the summary and successful sibling section when a detail fails.
  Identify the affected section, give actionable recovery guidance and
  allow retry of that section alone. Verification stays explicit.
  When verification confirms a working token or the server reports anonymous
  access, replace obsolete token repair steps in failed sections with a
  manual section retry. This includes a current status refresh after
  loading a sibling section. Keep loaded results and avoid claiming
  repository access.
  Distinguish a malformed section response from a disconnected local
  server. Only display metrics when the counts and medians are usable.
  Let users hide and show a loaded section without another request.
  Apply shared waits to all controls. Never start a request at expiry.
  Invalidate expanded results on input edits and new lookups. Ignore late
  responses for the old repository while honoring throttling.
  If the verified repository name changes between requests, keep results
  from different names separate. Hide the affected section's retry button.
  Display the verified public destination as plain text. Offer **Edit
  repository** and direct the user to verify the new address and select
  **Check pulse**. Restore the section control on the new summary.
  See [ADR 0021](../adr/0021-verified-rename-waits.md).

See [ADR 0013](../adr/0013-optional-maintenance-details.md) and
[ADR 0014](../adr/0014-analytics-evidence.md).

# Recovery controls

After a keyboard request, restore focus to the initiating button when
available. If it disappears or stays disabled, use the visible result,
recovery heading or replacement action. Preserve focus when the user
moves to another control during the request.
If a late limit disables **Verify token** as verification succeeds, move
keyboard focus to the verification result unless the user moved it first.

On load and after successful or failed API lookups, read `/api/auth/status`
without contacting GitHub. A direct `invalid_token` result sets **Token invalid**
without a refresh. Show **Anonymous** if the token was removed. An unrelated
failure preserves a known rejection while configured. Explain that
**Token invalid** describes the last failed check and direct users to
**Verify token** after replacement. Editing a repository keeps failed
verification steps visible. After a successful lookup with a token, preserve
**Token verified** if already verified, otherwise show **Token configured**.
Explain that verification covers the last check only and must be repeated
after replacement. A lookup can use the cache and never proves validity.
Ignore late status responses that would overwrite a newer result.

**Verify token** posts to `/api/auth/verify` with the
`X-Repo-Pulse: verify` header. Show **Token verified** only on explicit success.
Keep token entry and storage out of the page. Link to fixed GitHub settings
and documentation pages. Distinguish an anonymous request that needs authentication
from malformed or rejected credentials. For both malformed and rejected
tokens, explain that `make run` gives an assignment in `.env` precedence
over a shell export. Remove both values for anonymous access.

Only anonymous primary exhaustion suggests adding a token for a higher quota.
In that case, tell the user to restart with `make run` and reload the page
after adding the token. Note that even a blank assignment in `.env` overrides
the shell. Restarting the server alone leaves the countdown active.
For secondary throttling, display the increasing wait supplied by FastAPI.
When `stop` is true, hide **Retry**, label the remaining wait without inviting
a retry, and ask the user to investigate traffic. Name the appropriate
manual action only after traffic is under control and the wait ends.
A late throttle still applies even if another lookup supersedes it. Keep the
latest cards or current recovery steps, links and details visible alongside
the longest applicable wait. After an edit, direct
the user to **Check pulse** when the wait ends. If an issue or release
request triggered a stop, keep the stop instructions and original deadline
visible after the edit. Tell the user to check other GitHub traffic before
starting a new lookup. A late limit must never turn a successful
verification into a failed one or offer to repeat it. Keep the current
remedy and show any stop instructions alongside it, including after edits.
Preserve the action for a verification that still needs to be retried.
For a positive `retry_after_seconds`, show a live countdown and local deadline.
Keep the current page locked during a service wait. After a reload or
from another tab, the server enforces that wait only for the affected
operation. Display the remaining wait as a service failure, separately
from quota guidance. If a late quota response overlaps a service wait,
track each cause and deadline independently. Keep both partial-summary
countdowns synchronized during their service wait. Remove expired
countdowns and keep controls locked until the last wait expires.
Label service delays as **Service wait** in both partial-summary locations.
When a stop overlaps another failure, keep the diagnosis visible and
withhold retry prompts until all waits end and traffic is under control.
Keep the shared countdown available when a section retry replaces a timed
error with an untimed one. A later limit must still lock the page.
Keep the local time inside the countdown panel even at 320px.
See [ADR 0019](../adr/0019-service-retry-deadlines.md).
Prevent early submission, verification and retries during the wait, including
after an edit. Re-enable the controls at expiry without making a request.
**Retry lookup** and **Retry verification** repeat only the named action on demand. When a primary reset is
unknown and no delay is available, advise waiting at least one minute
without disabling retry. See [ADR 0010](../adr/0010-guided-recovery.md)
and [ADR 0011](../adr/0011-recovery-policy.md).

# Verification

- Automated: backend tests assert `/` serves the form and script hooks, and that `/static/app.js` and `/static/style.css` respond 200 (`make test`).
- Browser tests use Python Playwright, Chromium and a local FastAPI server with a mocked GitHub transport. Run `make browser-install` once, then `make browser-test`. Check that the panel offers the right action, a wait cannot trigger an automatic request, and a corrected lookup renders the summary.
