---
type: Spec
title: Repo Pulse frontend
description: Behavior contract for the static dashboard served at /.
tags: [frontend, dashboard, static]
timestamp: 2026-12-30T02:34:00Z
owner: Lila Brooks
deciders: [Lila Brooks]
---

# Purpose

The dashboard is hand-written static HTML/CSS/JS under `static/`, served by the backend. No build step, no Node toolchain, no external assets. It consumes only the API in `docs/specs/api.md`.

# Behavior

- Start with a short explanation of the maintenance questions the dashboard
  can answer. The example fills the repository field with `psf/requests`
  and focuses it. Only explicit submission starts a lookup.
- A single form accepts a repository as bare `owner/repo`, `github.com/owner/repo`, or a full `https://github.com/owner/repo[/...]` URL. Client-side parsing strips the scheme, a leading `www.`, any `github.com` host, a trailing `.git`, and any path/query/fragment beyond `owner/repo`, then fetches `GET /api/repo/{owner}/{repo}` with both segments URL-encoded. A non-GitHub host (e.g. `example.com/a/b`) is rejected with a clear message rather than mis-parsed, since repository data comes from the GitHub REST API only. Fewer than two segments is rejected as `owner/repo`.
- Reject unsafe owner and repository segments locally using the same character and length constraints as the API. Offer **Edit repository** for local input errors and server `invalid_repository` responses. Keep valid GitHub subpage and clone URLs usable.
- While editing a filled field, offer **Find a repository on GitHub**
  with the accepted formats, before submission. Hide this link during
  recovery. A local address error provides the same action alongside
  **Edit repository**. Keep a single search link visible at a time.
  Open a blank GitHub repository search in a separate tab only on request,
  without forwarding the entered text or a referrer. Preserve the input
  and let the user paste and submit the chosen URL explicitly.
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
  verdict unless the repository is archived. Include open issues and PRs,
  commits in 30 days, the latest stable GitHub release,
  license and a link to the repository on GitHub.
- Dark and light color schemes follow `prefers-color-scheme`. Keep the
  primary **Check pulse** button legible at rest, on hover and while
  pressed. Preserve the visible keyboard focus outline. In forced colors,
  use the system text color for commit bars and top author share.

# Result layout

Use a GNOME-inspired header bar with **Connection** on the right. Opening
it moves the search form down so the repository field and **Check pulse**
remain usable. Keep the lookup, results and recovery steps in one centered
column. Use the system font and local icons.

Lead with the verified repository name, description, license and observation
time. Label the verdict as **Push activity** and identify the default branch
as the scope of the commit count. Announce a successful lookup without
repeating the verdict in a second visible line. Keep errors, partial results
and waits visible.

Show **Checked** with the original **As of** UTC time immediately below
the verified name. Use **Checked again** when the previous successful
summary on this page had the same verified name, even after a redirect.
Keep this line visible when opening **Connection**. A repeat check can
reuse cached data. Never infer a cache hit or a new GitHub fetch from
the timestamp. Edits and new requests for summaries hide old results.
Next to UTC, **Local time & cache** expands to show the same observation
in the browser's local date, time and zone. Explain what **As of** means
and that a summary may be reused for up to five minutes. Close this
disclosure on a new lookup. Opening it makes no request.

For an archived repository lead with **Archived**, **Read-only**, the last
stable GitHub release if available and **Read project README**. Place past
activity under **View history**. Opening it makes no requests. Keep recovery
and any active wait accessible even when history is closed.

Group releases and issues in two stacked rows above the PR results. Each
row expands in place below its control. Place the latest stable GitHub
release beside **Show release frequency** and the open issue count beside
**Show issue closure times**. Use **Issues**
as the heading for both open and closed data. Label the linked count
with **open**, including when it is zero. Keep these
actions close to the top on phones. Provide direct links to the repository,
releases, issues and pull requests using the verified public repository
name, including after a rename. Show **License Unconfirmed** when the
identifier is missing or `NOASSERTION`. Use the existing **GitHub** link
to inspect it. Do not guess a file path or branch.

If no latest stable GitHub release was found, lead with **Read project
README** and keep **Check GitHub release history** as a secondary action.
A missing latest release alone cannot establish that the history is empty.
After a complete empty check, update that status in place, keep the check
time and remove the redundant toggle. Offer the README also when the
latest release is over 365 days old or a valid nonempty PR sample has no
merges. On unarchived repositories with disabled issues, put the one README
link beside the tracker as reporting guidance. Label the releases list
**View releases**.

Keep the closed PR results, merge dates, evidence limits and open PR
inactivity together ahead of secondary metrics. Link the open count at
the PR heading to open PRs and **Closed PRs** to recently updated closed
PRs when sampled. Show the latest sampled merge date above the results.
Show a multi-year span beside the duration and keep the full range under
**How PRs are counted**. Group the longest inactivity, draft caveat and
link to least recently updated open PRs under **Open PR inactivity**. Omit
this disclosure when there are no open PRs. Highlight a sample in which
bots opened a majority of the PRs. For a single merge, bring its date
alongside the warning about limited evidence. A complete sample with no
closed PRs and no open PRs needs only one explanation. Keep disabled,
unavailable and excluded data distinct from empty results.

Put the commit chart and contributor breakdown in an expandable development
section below the PR results. On narrow screens, reveal active days and
linked author counts when the section opens. Skip the empty chart and
share breakdown for a confirmed zero
commits. With one linked author show the count without a percentage.
Draw a share bar only when there are multiple linked authors. Keep activity
thresholds, sampling rules and request costs under **How these metrics are
calculated**. Explain there that open issues exclude pull requests and
the count is unavailable when the combined total cannot be separated.
When issue closure details are open, move the exclusion rule above the
sample in that panel. Keep any specific reason for an unavailable count
beside the count itself. Closing the panel or changing projects restores
the rule to the calculation notes. The explanation also stays accessible
there if details are disabled or fail to load.
Stars, forks and watchers remain available only in the API.
These disclosures use the current summary and make no additional requests.

At large text sizes, stack the header, search controls and detail actions
when they lose space. Keep comparison labels above their values and allow
dates to wrap without obscuring the next column. Preserve the table's
author headings and normal vertical scrolling.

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
Round durations of at least 100 days to whole days in the dashboard.

For each usable nonempty sample, show a single merge fraction with the
rounded percentage per group. Show median creation-to-merge time when
there are merges. Omit the median row if the sole group has no merges.
Keep partial-sample and single-merge warnings visible. Hide the table for
empty, disabled or unavailable samples.

- If all PRs came from user accounts, show one overall result. Explain
  under **How PRs are counted** that user accounts can belong to
  maintainers and can run automation.
- If no PRs were attributed to user accounts, show one overall result and
  a visible notice. Identify unknown author types separately from bots.
- Otherwise compare **All authors** and **User accounts** side by side in
  an accessible table, even when percentages or medians match. A nonempty
  user-account group with no merges shows its denominator, 0% and **No merges**.
  Explain beside the comparison that user accounts can belong to
  maintainers and can run automation.

Alongside the user-account explanation, clarify that outside contributors’
merge rate could be higher or lower. For a user group with zero or all
PRs merged, explain that the sample cannot predict an outside contributor’s
chances. Keep this caveat under **How PRs are counted** for all-user samples.

When bots opened a minority or half of the sample, explain their contribution
to the merges if every PR has a known author type. Never attribute unknown
authors' merges to bots. See [ADR 0024](../adr/0024-pr-author-breakdown.md)
and [ADR 0027](../adr/0027-conditional-pr-comparison.md).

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
show **Disabled** in a compact GitHub Issues row, omit the issue link and closure action
and keep PR counts independent. An unknown count by itself does not
disable issue details. When the optional request reports a disabled tracker,
show that result with its fetch time. Hide the conflicting count, issue
link and closure action until the next lookup. Move keyboard focus to
the explanation when the button disappears.
Display the UTC fetch time for the summary and each loaded section.
Retain it when showing cached data.

Show daily commit counts in chronological order with an accessible text
alternative and the number of active days. Suppress an incomplete chart.
For a truncated page with eligible commits, spell out the lower bound
in the push activity banner, for example **At least 100 commits in 30 days**.
Keep the compact **100+** count in Development with an adjacent explanation
of the lower bound. Use the eligible count after exclusions. Scope contributor
statistics to the sample. Compute the largest author's percentage over linked user commits,
excluding bots and unlinked commits. Explain exclusions and avoid a
percentage when the denominator is zero. See [ADR 0012](../adr/0012-maintenance-analytics.md).
Explain excluded out-of-window commits and included undated rows.
Avoid implying a complete 30-day history when dates are unavailable.

## Optional details

Show development, participation, PR handling and release age as separate
indicators. Keep the activity verdict independent of these measures.
Label a partial closed PR sample. Load issue and release details only on
explicit request, using the repository returned by the summary.

- For multiple closures show the sample size, median time to close and
  fraction closed within seven days. For a single closure show its date,
  elapsed time and limited evidence warning. Omit the percentage and
  median label. For multiple issues, label the reasons with the number
  of issues closed within seven days. Show nonzero GitHub reason counts
  for those closures only when all four categories are valid and sum to the
  seven-day total. Keep valid timing results if this breakdown is absent
  or inconsistent. Explain under **How these metrics are calculated**
  that the sample starts with up to 100 closed items in descending
  update order, then excludes PRs and issues with unusable dates.
  Treat disabled tracking, no closed issues and missing dates
  as distinct from a zero median.
  Put the observation dates and numbers of items examined and PRs excluded
  before the median. Explain next to the reasons that even a “completed”
  label cannot verify a fix or show when anyone first replied. Qualify
  the percentage as applying to sampled closures.
  Show the number of closures dated before creation separately from
  missing or future dates. Validate that this count is a positive subset
  of the skipped total when present. Show unavailable metrics when all
  observations were excluded. See [ADR 0020](../adr/0020-issue-and-release-evidence.md).
- For releases lead with the number published in the past 365 days and
  publication range, then the median gap in that window. With two releases
  call it the gap between them. Keep the total stable sample size in the
  coverage information. Explain missing intervals when
  fewer than two releases qualify. Flag incomplete samples and avoid
  presenting a partial count as an exact annual total. When publications
  share a UTC date, give the distinct date count beside the annual count
  and put the gap under **Time between publications**. Omit inconsistent
  date counts. See [ADR 0028](../adr/0028-maintenance-context.md).
- On deliberate expansion reveal the result through the issue scope note
  or the release details if it extends below the viewport. Use an instant
  scroll, keep the control in view and allow scrolling through long results.
  Leave the page still if the result fits or the user moved on while waiting.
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

Keep token status and **Check authentication** under **Connection**. Start with
the disclosure closed. Surface rejected credentials during recovery and
keep verification an explicit user action. Opening the disclosure makes
no GitHub request. Before the first lookup, place verification feedback
immediately after **Connection**, above the introduction and form.
On narrow screens reveal the diagnosis, steps and any countdown on a
deliberate failure response. Keep the control in view when possible.
Do not scroll or reclaim focus if the user has moved on. A queued scroll
event from the previous result does not count as new navigation if the
viewport has stayed in place since the retry. Allow vertical
scrolling through long messages and enlarged text.

After a keyboard request, restore focus to the initiating button when
available. If it disappears or stays disabled, use the visible result,
recovery heading or replacement action. Preserve focus when the user
moves to another control during the request.
If a late limit disables **Check authentication** as verification succeeds, move
keyboard focus to the verification result unless the user moved it first.

On load and after successful or failed API lookups, read `/api/auth/status`
without contacting GitHub. A direct `invalid_token` result sets **Last check failed**
without a refresh. Show **Anonymous** if the token was removed. An unrelated
failure preserves a known rejection while configured. Explain that
the last check can precede a server restart. Direct users to
**Check authentication** to verify a new token or confirm anonymous access.
Editing a repository keeps failed
verification steps visible. After a successful lookup with a token, preserve
**Token verified** if already verified, otherwise show **Token configured**.
Explain that verification covers the last check only and must be repeated
after replacement. A lookup can use the cache and never proves validity.
Ignore late status responses that would overwrite a newer result.

**Check authentication** posts to `/api/auth/verify` with the
`X-Repo-Pulse: verify` header. Show **Token verified** only on explicit success.
Keep token entry and storage out of the page. Link to fixed GitHub settings
and documentation pages. Distinguish an anonymous request that needs authentication
from malformed or rejected credentials. For both malformed and rejected
tokens, identify the problem with the server token. Put **Don’t have
server access?** immediately below the diagnosis for lookups, standalone
checks and optional sections. Tell readers to keep the tab open, request
a replacement and restart from the server operator without sharing tokens,
then use **Connection** and **Check authentication** once the operator
confirms the restart. In a failed section, place one shared **Go to
Connection** button after both sets of instructions, outside the
browser-only guidance and the operator disclosure. Keep it available
when the disclosure is open or closed. It opens **Connection** and
focuses the verification control without submitting. A wait continues
to block verification. Keep **Anonymous** intact alongside **Check
authentication** at 320px.

Keep server setup and token management links together in a closed disclosure
below that guidance. Opening it makes no request. Explain how to stop and
restart the server, where to replace the value and how to verify the result.
Explain that `make run` gives an assignment in `.env` precedence over a shell
export. Offer separate choices for replacement and anonymous access.
Remove both values for anonymous access.

Remember a failed summary's parsed repository name in the page only for
an invalid token. On successful verification or confirmed anonymous mode
from a manual check, name that repository and relabel the submit action
**Retry lookup**. Restore **Check pulse** when editing the address or
starting the next lookup. Never revive an old target after an edit,
including edits while verification is pending. Standalone verification
has no lookup to resume. For each interrupted section, offer **Back to Issues**
or **Back to Releases**. Following the link opens collapsed history when
necessary and focuses **Retry issue details** or **Retry release details**
without submitting. Keep loaded results and
clear stale links after an address change. Do not automatically retry or
suggest that credential acceptance establishes repository access.

Only anonymous primary exhaustion suggests adding a token for a higher quota.
For both lookups and sections, say that retrying needs no token.
Keep setup instructions and the token guide inside a closed **Increase the
limit with a GitHub token** disclosure below the countdown (when present)
and retry controls. Opening it sends no request and leaves the retry button
in place. Explain that restarting with `make run` and reloading
after adding a token clears the address and any open results. Note that
even a blank assignment in `.env` overrides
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
Keep the local time inside the countdown panel even at 320px. Wrap
before the clock so AM or PM stays with the time on both the main
and shared countdowns. Allow reflow for enlarged text.
See [ADR 0019](../adr/0019-service-retry-deadlines.md).
Prevent early submission, verification and retries during the wait, including
after an edit. Re-enable the controls at expiry without making a request.
At quota expiry replace the wait instruction with the matching manual
action. Show **Ready to retry** for a timed quota failure with a retry
action once all waits expire. Keep the retry button in place as the
countdown disappears, including when instructions wrap on a phone.
For a timed service error, use **Service wait ended** and retain the
instruction to wait for GitHub to recover. Expiry cannot establish that.
Put any instruction to pause competing traffic before retrying.
Do not replace an independent error or a stop instruction with a retry.
When archive history is closed direct the user back to it. Identify API
details with a supplied wait as the original response.
**Retry lookup** and **Retry verification** repeat only the named action
on demand. When a primary reset is unknown and no delay is available,
advise waiting at least one minute beside the enabled retry action.
See [ADR 0010](../adr/0010-guided-recovery.md)
and [ADR 0011](../adr/0011-recovery-policy.md).

# Verification

- Automated: backend tests assert `/` serves the form and script hooks, and that `/static/app.js` and `/static/style.css` respond 200 (`make test`).
- Browser tests use Python Playwright, Chromium and a local FastAPI server with a mocked GitHub transport. Run `make browser-install` once, then `make browser-test`. Check that the panel offers the right action, a wait cannot trigger an automatic request, and a corrected lookup renders the summary.
