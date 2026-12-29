# Repo Pulse

[![CI](https://github.com/lilabrooks/repo-pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/lilabrooks/repo-pulse/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](#quickstart)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](docs/adr/0001-python-web-stack.md)
[![MIT license](https://img.shields.io/badge/MIT-green)](LICENSE)

Repo Pulse is a local Python dashboard built with FastAPI. Enter a public
GitHub repository to see recent commits, pull request (PR) merge times,
issue closure times and release frequency.

If a lookup fails, the dashboard shows how to [fix a rejected token](#check-your-github-token),
[check permissions](#check-repository-permissions) or [wait out a rate limit](#github-api-rate-limit-reached).
If only the closed PR request times out, you can still [use the other results](#partial-results).

[Quickstart](#quickstart) · [Activity verdicts](#activity-verdicts) · [Maintenance](#maintenance) · [Optional GitHub token](#optional-github-token) · [Error recovery](#error-recovery) · [API and tests](#api-and-tests) · [Project docs](#project-docs)

## Quickstart

Start without a token. You need Git, Python 3.12+ (`python3` with `venv`),
`make`, a POSIX shell and internet access.

```sh
git clone https://github.com/lilabrooks/repo-pulse.git
cd repo-pulse
make run
```

The first run creates `.venv` and installs the dependencies. Leave that
terminal running.

1. Open [localhost:8000](http://localhost:8000).
2. Enter `psf/requests` or paste a URL such as `github.com/psf/requests`.
3. Select **Check pulse**. Look for the repository name, a verdict and the summary cards.
4. Under **Explore maintenance details**, select **Load issue details**
   or **Load release details** to see more.

If you see an error, [find the matching dashboard message](#error-recovery).
When you're done, press **Ctrl+C** in the terminal to stop the server.

*All screenshots show the running app with simulated GitHub responses.*

![Repo Pulse shows 21 active days, five linked authors, a median merge time of 2.5 days and a release 12 days ago](docs/images/dashboard.jpg)

## Activity verdicts

The verdict uses whole days since the last push. The commit count covers
up to 100 commits on the default branch in the last 30 days and does
not affect the verdict.

| Verdict | Meaning |
| --- | --- |
| Active | Last push was 0–7 days ago. |
| Quiet | Last push was 8–90 days ago. |
| Dormant | Last push was over 90 days ago, or no push was recorded. |
| Unknown | The reported push is in the future. Check your system clock. |
| Archived | GitHub marks the repository as archived. This overrides the other verdicts. |

## Maintenance

Read these measures alongside the verdict. A recent push can earn an
**Active** label even when contributions have been waiting for months.
In this example, 42 of the last 50 closed PRs by update time merged,
yet one open PR has gone 47 days without an update. Check the date range
and sample size before drawing conclusions.

![42 of 50 PRs merged overall, including 31 of 38 opened by user accounts. The median time to close an issue was six days. The median interval between stable releases was 30 days.](docs/images/maintenance.jpg)

- **Commit activity** shows the distribution of default-branch commit dates.
  Each bar covers 24 hours. A **+** means more commits exist beyond the
  first page. Repo Pulse hides incomplete charts and excludes dates outside
  the 30-day window. It flags undated commits that GitHub returned for
  that window and includes them in totals and participation.
- **Top author share** shows the largest share of linked user commits
  by a single author.
  This measures commit concentration. It cannot tell you how much work
  each person did or who maintains the project.
  Bots and unlinked authors are counted separately. On busy projects,
  the sample covers only the first 100 commits GitHub returns.
- **Release age** measures time since publication of the release GitHub
  marks as latest. Some projects publish packages without GitHub releases.
- **Open pull requests** show how long the least recently updated PR
  has gone without an update. A single old draft can dominate this number.
  If GitHub omits the last page while indicating more results, the dashboard
  shows a minimum PR count. The open issue count is unavailable in that case
  or when the PR count exceeds the combined total.
- **Time to merge** uses up to 50 closed PRs ordered by their last update.
  The median runs from creation to merge, including draft time. PRs closed
  without merging count toward the sample but don't affect the median.
  Both columns exclude PRs with merge dates in the future or before
  PR creation. Repo Pulse reports each exclusion count separately.
  The merge percentage uses the remaining closed PRs in each column.
  Neither measure tells you how quickly a reviewer first responded.
- Compare **All authors** with **User accounts** to see how automated
  updates may affect merge rates and times. In the screenshot, 10 bot
  PRs and two PRs with unknown author types count only in the overall
  figures. The other 38 count in both columns. GitHub user accounts
  can also run automation.
  If only the author counts disagree, the dashboard hides the comparison.
  If the overall figures disagree, it hides the closed PR metrics. Open
  PRs and other maintenance details remain available.

If a repository disables pull requests, Repo Pulse skips both PR lists.
It still shows commits and releases. The combined open item count cannot
reliably tell you how many issues are open, so that count is unavailable.
If issue tracking itself is off, **Open issues** shows **Disabled**.
Any available PR counts still appear.

### Explore maintenance details

Select either section independently. If one fails, the summary and any
other results stay visible. Follow the [recovery steps](#error-recovery)
in the affected section. A rate limit can pause all requests. Hide and
show loaded results without spending more quota.

| Action | What to look for |
| --- | --- |
| **Load issue details** | Median time to close and the share of sampled closed issues that closed within seven days. This excludes unresolved issues. Closures can include duplicates and declined requests. |
| **Load release details** | The sample includes all stable releases with usable publication dates on the page. **Last 365 days** counts only those published in that window. The median interval requires at least two releases in the window. |

Each section uses one page of up to 100 items. A **partial sample** means
there are more pages or some dates are unusable.

- **Issues** start with the most recently updated closed items and exclude
  pull requests. A page with 99 PRs and one issue can show **100% (1 of 1)**.
  Repo Pulse skips issues dated closed before they were created and
  reports how many were excluded. If no usable closures remain, the
  median and seven-day percentage are unavailable.
- **Releases** exclude drafts and prereleases. In the maintenance screenshot,
  four of the five sampled releases fall within the past 365 days. The
  median uses the three gaps between those four publications. A partial
  annual count is a lower bound, and missing releases can change the median.

<details>
<summary>Screenshot · An issue lookup fails while release details remain available</summary>

![GitHub denies read access to Issues. The dashboard shows recovery steps and a button to retry just that section alongside the release results.](docs/images/maintenance-recovery.jpg)

</details>

### Requests and caching

A fresh summary normally costs five GitHub requests, or three when
the repository disables pull requests. Each additional
section normally costs two, one to recheck public visibility and one to
fetch the data. If two tabs ask the same server for the same summary or
section at the same time, they share one lookup. Both see the same result
or error. Retries stay manual.

The server skips caching summaries with a closed PR request failure or
inverted merge dates. It caches other successful results for five minutes,
even if the repository becomes private during that time. Reusing a result
preserves its original fetch time. The server removes expired entries in
small batches as you use the dashboard.
Editing the address or running a new lookup clears the displayed results.

## Optional GitHub token

A [personal access token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)
raises the primary request limit. Repo Pulse still shows only public repositories.

If **Token invalid** interrupted an issue or release lookup, follow
[the token recovery steps](#check-your-github-token) to keep your results.

### Initial setup

1. Stop the server. If you don't have a `.env` file, copy [`.env.example`](.env.example)
   to `.env` in the project root. Replace `value` in `GITHUB_TOKEN=value`
   with your token. Leave no spaces around `=`. Keep the token out of Git
   and the dashboard.
2. Restart with `make run` and reload the page. **Token configured** means
   the server found a value. A cached lookup can also show this badge.
3. Select **Verify token**. **Token verified** means GitHub accepted the
   token at the last account check. Verify again after replacing it.
4. Enter the repository address again and select **Check pulse**.

You can export `GITHUB_TOKEN` in your shell instead. With `make run`,
**even a blank assignment in `.env` overrides the shell**. For **Anonymous**
access, clear both values, restart and reload.

**If startup says “Cannot load .env”**, check that the file is readable,
saved as UTF-8 and contains at most one token assignment. Blank lines and
full-line comments are fine. Remove other settings, inline comments and
shell expressions. Check the [token file syntax](docs/adr/0025-safe-token-startup.md#decision)
for allowed characters, quotes and the optional `export` prefix. Run
`make run` again. The launcher reads the file as data and stops before
opening the dashboard if it cannot load it safely.

## Error recovery

Follow the dashboard message. A 502 can mean a rejected token or a GitHub
outage. Open **API details** for the server's explanation when available.

[Token errors](#check-your-github-token) · [Primary limit](#github-api-rate-limit-reached) · [Secondary limit](#github-secondary-rate-limit) · [Permissions](#check-repository-permissions) · [Partial results](#partial-results) · [Service delays](#github-service-delays) · [Other messages](#other-messages)

If only an optional section fails, follow the message in that section.

- **Repository name changed** — Check the new name shown in the affected
  section against the public address on GitHub.
  Select **Edit repository**, enter the new `owner/repo`, then select
  **Check pulse**. This refreshes the summary and clears expanded results.
- **GitHub keeps limiting requests** — [Check other GitHub traffic](#github-secondary-rate-limit)
  and wait for the countdown to end, even if you edit the address.
- **Access restricted for legal reasons** — Check the access policy with
  your administrator. The affected section has no retry button.
- **Other errors** — After fixing the problem, select **Retry issue details**
  or **Retry release details** to keep the other results visible.

### Check your GitHub token

**Token invalid** means the last token check found a formatting error
or GitHub rejected the token. Check for extra spaces, expiration or
revocation. If you already replaced the token and restarted the server,
select **Verify token** again. A missing repository or a permissions
error can leave the previous badge in place.

1. **Keep the dashboard open.** Reloading or selecting **Check pulse**
   clears expanded results.
2. Stop the server. Replace `GITHUB_TOKEN` in `.env` or your shell.
   To switch to anonymous access, remove it from both. A value in `.env`
   overrides the shell, even when blank.
3. Restart with `make run`. Once any countdown ends, select **Verify token**
   in the same tab. Look for **Token verified** or **Anonymous**.
4. Select **Retry issue details** or **Retry release details** in the
   failed section. If the summary failed, select **Check pulse** instead.

<img src="docs/images/invalid-token.jpg" width="736" alt="The last token check failed. Replace or remove the token, restart the server and select Verify token.">

**Authentication required** means the request went out without a token.
Check that the repository opens while signed out of GitHub. If it does,
try again with a [personal access token](#optional-github-token).

<details>
<summary>Screenshot · Invalid token during a rate limit</summary>

An earlier lookup hit a rate limit. The timer blocks requests, but the
repair steps stay visible. Waiting alone won't fix the rejected token.

<img src="docs/images/token-during-rate-limit.jpg" width="375" alt="Token repair steps and settings links remain visible while a 30-second GitHub wait disables verification and lookup">

</details>

### GitHub API rate limit reached

You've used up the primary quota. Wait for the countdown to end, then
retry. If there's no countdown, **wait at least one minute** even if the
button is enabled. If you're anonymous, you can [add a token](#optional-github-token)
for a higher limit. Restart the server and reload the page after adding it.

<details>
<summary>Screenshot · Anonymous lookup with two minutes until the quota resets</summary>

<img src="docs/images/primary-rate-limit.jpg" width="736" alt="The primary limit pauses lookups and offers a token setup guide for a higher quota">

</details>

### GitHub secondary rate limit

Pause other tools making GitHub requests. If you see **Stop retrying**,
investigate that traffic before sending another request, even if a longer
primary limit arrives. Otherwise, wait for all countdowns to end and retry
only the failed request. Repo Pulse never retries automatically.

<img src="docs/images/rate-limit.jpg" width="736" alt="Secondary rate limit with 75 seconds remaining, a local retry time and disabled request buttons">

If GitHub gives no timing for a secondary limit, Repo Pulse starts
with a one-minute secondary delay.
Each consecutive secondary limit doubles the previous secondary delay
up to 15 minutes. Repo Pulse always honors longer waits from GitHub.
A later primary reset can extend the current countdown without
increasing the next secondary delay.

A rate limit from an earlier lookup still applies if you edit the
repository address or verify a token while that lookup is in progress.
Once the wait ends, follow the action for your latest request.

- If verification failed, follow the recovery steps and select
  **Retry verification** when available.
- If verification succeeded, select **Check pulse** for the current
  address. You don't need to verify the token again.
- If you only edited the address, select **Check pulse** to look up
  the new repository.

The running server enforces rate limits across tabs. Reloading can hide
the timer, but early requests still stop at the server. Cached summaries
remain available. After three failed retries, **stop and check other
GitHub traffic**. Once traffic is under control and the wait ends,
select the action for the failed request once.

| Failed request | After the countdown | After three failed retries and the wait |
| --- | --- | --- |
| Repository summary | **Retry lookup** | **Check pulse** |
| Token verification | **Retry verification** | **Verify token** |
| Issue closure | **Retry issue details** | **Load issue details** |
| Release frequency | **Retry release details** | **Load release details** |

<details>
<summary>Screenshot · GitHub keeps limiting requests after three retries</summary>

The screenshot shows a repository lookup after the third failed retry.

<img src="docs/images/repeated-rate-limit.jpg" width="375" alt="The stop message shows 24 seconds remaining and asks the user to investigate traffic before another lookup">

</details>

### Check repository permissions

Open the repository while signed out of GitHub to confirm it’s public.

- **Anonymous** — Check the repository URL. If access is still blocked,
  contact the repository owner.
- **Token in use** — Check that the token has the read permission named
  on the dashboard. You can also [try anonymous access](#check-your-github-token).
- **Authorize single sign-on (SSO)** — Sign in through your organization
  and check the token’s SSO authorization in GitHub settings. If access
  is still blocked, contact your organization administrator.

<details>
<summary>Screenshot · Token verified but access denied</summary>

The account check succeeded, but GitHub denied access to pull requests.
Check the token's read access to **Pull requests** or try anonymous access.
After several failed sign-ins, wait before trying again.

<img src="docs/images/verified-access-denied.jpg" width="375" alt="Token verified appears above an error asking the user to check read access to pull requests">

</details>

### Partial results

**Partial results** appears near the search box when a timeout,
connection failure or GitHub server error affects only the closed PR
sample. You can still read the other cards. Select **See recovery steps**
to jump to the affected card. Invalid tokens, access failures and rate
limits still block the whole summary.

**Keep the dashboard tab open during a service wait.** Repo Pulse doesn't cache
partial results. Reloading clears the cards, and repeating the lookup
before the countdown ends can return HTTP 502.

<img src="docs/images/partial-results.jpg" width="736" alt="A 35-second wait appears above the usable summary. Only the median PR merge time is unavailable among the four indicators.">

The **Pull requests** card shows what to do next. In this example,
check [GitHub Status](https://www.githubstatus.com/). Once service
recovers and the countdown ends, select **Check pulse** to refresh
the summary. For a connection timeout, check your network, VPN and
firewall first.

<img src="docs/images/partial-recovery.jpg" width="736" alt="The Closed PRs unavailable panel links to GitHub Status and asks you to select Check pulse after the 35-second wait. The open PR count stays visible.">

### GitHub service delays

If GitHub asks you to wait during an outage, the dashboard pauses new
requests on that page. The running server enforces the wait for the
failed operation across reloads and tabs. For example, if issue details fail,
another tab can still load release details. When the countdown ends,
retry the failed request manually. If a rate limit also applies, wait
for both countdowns to end and follow any stop instructions.
After a verified rename, the same wait applies under the old and new
names. The server keeps these waits in memory and clears them on restart.

### Other messages

- **Check the repository address** or **Repository not found** — Select
  **Edit repository** and paste the current public URL. Missing, private
  and internal repositories share the same 404 response.
- **GitHub denied token verification** — Check that you used a personal
  access token and review account restrictions.
- **Unexpected GitHub response** — Token verification received an unusable
  response. Check [GitHub Status](https://www.githubstatus.com/) and select
  **Retry verification** once service recovers and any wait ends.
- **GitHub service error**, **Request timed out** or **Unexpected response for this repository URL** —
  Check [GitHub Status](https://www.githubstatus.com/). Confirm the repository URL
  for a lookup. Retry after service recovers and any wait ends.
- **Check certificate trust** — Check the clock on the computer running
  Repo Pulse. If your network inspects HTTPS, ask your administrator for
  an approved certificate bundle. Follow the [HTTPX certificate settings](https://www.python-httpx.org/advanced/ssl/)
  and restart with `make run`. Keep TLS verification enabled. If this
  only affected closed PRs, select **Check pulse** after the fix.
- **Access restricted for legal reasons** — An upstream service reported
  HTTP 451. Ask your administrator about the applicable access policy.
  Repeating the request won't lift the restriction.
- **Connection timed out** or **Check your connection** — Check access to
  `api.github.com`, including your VPN and firewall.
- **Could not reach Repo Pulse** — Start the local server with `make run`.
  For **Could not display this summary**, reload the page and try again.

## API and tests

With the server running, try these requests in a second terminal.

```sh
curl http://localhost:8000/api/health
curl http://localhost:8000/api/auth/status
curl http://localhost:8000/api/repo/psf/requests
```

The health check returns `{"status":"ok"}`. Token status reports
`configured` or `anonymous`. Both checks run locally. Of the three requests
above, only the repository lookup can contact GitHub. **Verify token** and
the optional maintenance sections can also contact GitHub.

To request the optional sections directly, use the following endpoints.

```sh
curl http://localhost:8000/api/maintenance/psf/requests/issues
curl http://localhost:8000/api/maintenance/psf/requests/releases
```

Repo Pulse v3.0.0 adds two HTTP 502 error codes and changes how
`make run` reads token files. See the [upgrade notes](docs/releases/v3.0.0.md#before-upgrading)
and [API reference](docs/specs/api.md). If you're upgrading from v1,
also review the [v2.0.0 changes](docs/releases/v2.0.0.md#breaking-api-changes).

With the server running, open the [interactive API docs](http://localhost:8000/docs)
and expand **GET /api/repo/{owner}/{repo}**. Under **Responses**, compare
the HTTP 200 examples for available, disabled and temporarily unavailable
pull requests. A partial result can include a `Retry-After` header even
when the lookup succeeds. Compare the **502** examples for a rejected
token, a GitHub outage, a certificate problem or a legal restriction.
The **503** examples cover quota exhaustion
and secondary throttling. You can also [view the OpenAPI schema](http://localhost:8000/openapi.json).

Run `make test` from the project root. After installation the Python
suite runs offline. It validates the published OpenAPI examples, error
fields and response headers against simulated responses.
For browser tests, install Playwright and headless Chromium once and
again whenever the [Playwright pin](requirements-browser.txt) changes.

```sh
make browser-install
make browser-test
```

Both suites simulate GitHub responses. Pull requests into `main` require
[Python tests](.github/workflows/ci.yml), including the browser suite,
and [CodeQL](.github/workflows/codeql.yml). CodeQL scans Python, JavaScript
and GitHub Actions with read-only permissions on pull requests, including
forks. First-time contributors may need a maintainer to approve the run.

## Project docs

[Project goal](docs/GOAL.md) · [Specs](docs/specs/index.md) · [Architecture decisions](docs/adr/index.md) · [OKF documentation](docs/index.md) · [Security reporting](SECURITY.md) · [MIT license](LICENSE)

Repo Pulse started with [claude-okf-repo-kit](https://github.com/lilabrooks/claude-okf-repo-kit)
and was built primarily with Claude Code. Codex contributed to the GitHub client,
error recovery, visibility checks, tests, CI, and documentation.
