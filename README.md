# Repo Pulse

[![CI](https://github.com/lilabrooks/repo-pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/lilabrooks/repo-pulse/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](#quickstart)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](docs/adr/0001-python-web-stack.md)
[![MIT license](https://img.shields.io/badge/MIT-green)](LICENSE)

Repo Pulse is a local Python dashboard built with FastAPI. Before you
add a dependency, enter its public GitHub repository to see how often
it ships releases and how long pull requests (PRs) take to merge. Compare
[merge times by author type](#pull-request-merge-times) to see how bot
updates can skew the overall median.

If a request fails, the dashboard explains how to [fix a rejected token](#check-your-github-token),
[wait for a quota reset](#github-api-rate-limit-reached) or
[reduce traffic after a secondary limit](#github-secondary-rate-limit).

[Quickstart](#quickstart) · [Activity verdicts](#activity-verdicts) · [Maintenance](#maintenance) · [Error recovery](#error-recovery) · [Optional GitHub token](#optional-github-token) · [API and tests](#api-and-tests) · [Project docs](#project-docs)

![Repo Pulse shows a release 12 days ago, 142 open issues and a 2.5-day median merge time for both PR groups.](docs/images/dashboard.jpg)

*Screenshots show the running app with simulated GitHub responses.*

## Quickstart

Start without a token. You need Git, Python 3.12+ (`python3` with `venv`),
`make`, a POSIX shell and internet access.

```sh
git clone https://github.com/lilabrooks/repo-pulse.git
cd repo-pulse
make run
```

The first run creates `.venv` and installs dependencies. Leave the terminal open.
The GNOME-inspired dashboard follows your browser’s light or dark theme.
You don’t need the GNOME desktop or a frontend build step.

1. Open [localhost:8000](http://localhost:8000).
2. Choose the `psf/requests` example or paste a public GitHub repository URL.
3. Select **Check pulse**. Confirm the repository name, then compare the latest release with recent pushes and pull requests.
4. Select **Show release frequency** or **Show issue closure times** to investigate further. Each section loads on request. If the repository has disabled issues, the closure action stays hidden.

If you only know a description, select **Find a repository on GitHub**
while editing the filled field. Search in the new tab, then paste the
repository URL back here and select **Check pulse**. The search opens
with a blank query and Repo Pulse keeps your entry in place.

If GitHub has no latest stable release, select **Read project README** to
look for installation instructions or another release channel. You can
still select **Check GitHub release history** to look for earlier releases.
When issues are disabled, look beside the tracker for reporting guidance.
**License Unconfirmed** means GitHub could not identify the license.
Use the **GitHub** link by the project name to inspect it.

Archived projects show their read-only status, README link and last stable
release when available. Expand **View history** for past activity. Issue
and release details still load only when you request them.

Expand **Development · 30 days** for the daily commit chart and contributor
breakdown. **How these metrics are calculated** explains activity
thresholds, sampling rules and request costs. Both sections use the
results already loaded.

Open issues already exclude pull requests. If Repo Pulse cannot separate
the counts, it shows **Unavailable**. The counting rule appears in the
calculation notes and moves above the sample when you open issue details.

If a request fails, [find the dashboard message](#error-recovery).
Press **Ctrl+C** in the terminal to stop the server.

## Activity verdicts

**Push activity** describes how recently the project received a push.
A repository can be **Active** even if it hasn't published a stable release
in years. Expand **Open PR inactivity** to check the longest time an open PR
has gone without an update and see the least recently updated PRs on GitHub.
A single draft can set that value.

| Verdict | Last push in whole days |
| --- | --- |
| Active | 0–7 days ago |
| Quiet | 8–90 days ago |
| Dormant | Over 90 days ago or no recorded push |
| Unknown | Future date. Check your system clock. |
| Archived | GitHub marks the repository as archived. This overrides push dates. |

## Maintenance

### Pull request merge times

If user accounts opened every sampled PR, Repo Pulse shows a single
summary. If GitHub identified no user accounts, the summary explains why
there is no comparison. When the sample mixes user accounts with bots
or unknown account types, Repo Pulse compares **All authors** with
**User accounts**, even if their median times match.

This example shows a second repository. Bots opened 40 of the 50 most
recently updated closed PRs. The median time to merge was **10 minutes**
overall and **20 days** for
PRs opened by user accounts. Only three user-account PRs merged, so
check the sample size before drawing conclusions.

<img src="docs/images/pr-comparison.jpg" width="736" alt="PR comparison in a repository with 40 bot PRs. Overall, 43 of 50 merged (86%). For user accounts, 3 of 10 merged (30%).">

**All authors** includes bots and unknown author types.
GitHub user accounts can belong to maintainers and can run automation.
Both medians measure the time from creation to merge, including drafts.
First review times can differ.
Check the merge fraction and latest sampled merge date before using the
median. Open **How PRs are counted** for the full range and author counts.
The open count and **Closed PRs** link to live GitHub lists, which can
change after the dashboard loads.

<details>
<summary>How Repo Pulse counts commits, PRs and issues</summary>

- **Commit activity** covers up to 100 default-branch commits over 30 days.
  Each bar spans 24 hours. A **+** indicates more results. Repo Pulse
  hides incomplete charts, excludes dates outside the window and flags
  undated rows included in totals and participation.
- **Top author share** uses commits linked to user accounts. Bots and
  unlinked commits count separately. One linked author gets a count
  alone. The share bar compares contributions across multiple accounts.
- **Time to merge** uses up to 50 closed PRs ordered by last update.
  PRs closed without merging count toward the sample but do not affect
  the median. Both groups exclude merges dated in the future or before
  creation. Repo Pulse reports these exclusions separately.
  Conflicting author counts hide the comparison.
  Conflicting totals hide the closed PR metrics.
- **Issues** shows the open count beside the action for closed-issue
  statistics. The count is unavailable when PRs are disabled, the PR count
  is uncertain or it exceeds the combined count. A missing last page can
  leave only a minimum PR count. When tracking is off, **GitHub Issues**
  shows **Disabled**. Available PR figures remain visible.

</details>

### Explore maintenance details

Each section loads independently. In the expanded rows below, three of four
sampled issues closed within a week. Four stable releases in the past
year give three intervals between releases.

<img src="docs/images/maintenance.jpg" width="736" alt="Issue closure and release frequency. Median time to close was six days. Four of five sampled stable releases fell within 365 days, with a median interval of 30 days.">

- **Show issue closure times** samples up to 100 recently updated closed items,
  then excludes PRs. Check the remaining count and closure dates above
  the median. For closures within a week, GitHub's reasons show how many
  were marked completed, not planned, duplicate or unknown. A closure
  alone cannot tell you when someone replied or whether a bug was fixed.
  For one issue, the dashboard shows its elapsed time and omits the percentage.
  Open issues are outside the sample. If no usable dates remain, the
  dashboard leaves the median and percentage unavailable.
- **Show release frequency** samples up to 100 releases, excluding drafts
  and prereleases. The annual count comes first. Two stable releases
  in the last 365 days give one gap. When releases share a UTC date,
  check the number of distinct dates and expand **Time between publications**
  for the interval. The summary shows the age of
  the release GitHub marks as latest.

A **partial sample** means more pages exist or some dates were unusable.
For example, Repo Pulse skips issues dated closed before creation.
A partial annual release count is a lower bound. Check the sample sizes
and date ranges on each card.

<details>
<summary>Requests and caching</summary>

A fresh summary usually takes five GitHub requests, or three when PRs
are disabled. Each optional section normally takes two more, including
a public visibility check. Simultaneous requests for the same result
on one server share a lookup.

**Checked again** below the repository name confirms a repeat lookup.
**As of** shows when Repo Pulse collected the data, so the time may stay
the same. Expand **Local time & cache** to see that UTC reading in your
browser’s time zone. The server caches successful results for five minutes with their
original fetch time, even if a repository becomes private during that period.
It skips summaries with a failed closed PR request or a merge dated
before creation. Hide and reopen a loaded section without extra calls.
Editing the address or starting a new lookup clears the displayed results.

</details>

## Error recovery

Find the message on the dashboard. A 502 can mean a rejected token or a
GitHub outage. Open **API details** for the server's explanation when available.

| Dashboard message | First action |
| --- | --- |
| [GitHub token error](#check-your-github-token) | Ask the server operator to replace the token and restart Repo Pulse, or follow the local setup steps if you run it. |
| [GitHub API rate limit reached](#github-api-rate-limit-reached) | Wait for the primary quota to reset. |
| [GitHub secondary rate limit](#github-secondary-rate-limit) | Pause other GitHub requests and follow the countdown. |
| [Check repository permissions](#check-repository-permissions) | Open the repository while signed out. |
| [Partial results](#partial-results) | Keep the tab open and select **See recovery steps**. |
| [GitHub service error](#github-service-delays) | Check GitHub Status and respect the service wait. |
| [Repository not found](#other-messages) | Check the public URL and select **Edit repository**. |

### Check your GitHub token

**Last check failed** means Repo Pulse found a formatting error or GitHub
rejected the server token. Keep this tab open to preserve your results.
A missing repository or permission error can leave the previous badge in place.

**Don’t have server access?** Ask the person running Repo Pulse to replace
the server token and restart the app. Never share tokens. Once they confirm
the restart, select **Check authentication** under **Connection**.

<details>
<summary>Run the server? Update or remove the token</summary>

Stop the server with **Ctrl+C**. Check for extra spaces, expiration or
revocation. To stay authenticated, replace `GITHUB_TOKEN` in `.env` or
your shell. Even a blank assignment in `.env` overrides the shell.
For anonymous access, remove it from both places. Restart with `make run`
in the same terminal and select **Check authentication** under **Connection**.

</details>

Wait for any countdowns to end before checking. **Token verified** means
GitHub accepted the token. **Anonymous** confirms the server has no token.
Neither result automatically repeats the request or establishes repository access.

- For a failed summary, confirm the repository name and select **Retry lookup**. Editing the address restores **Check pulse**.
- In a failed panel, use **Go to Connection** below both sets of instructions. After checking, use **Back to Issues** or **Back to Releases** to return to the panel. These shortcuts move focus without sending a request. Select **Retry issue details** or **Retry release details** to try again. The other results stay open.

<img src="docs/images/invalid-token.jpg" width="736" alt="Instructions for requesting a server restart and checking authentication, with local token setup collapsed below.">

**Authentication required** means the request went out without a token.
Confirm the repository is public, then try a [personal access token](#optional-github-token).

<details>
<summary>Invalid token during a rate limit</summary>

Waiting alone won't fix a rejected token. The timer blocks requests while
the repair steps remain visible.

<img src="docs/images/token-during-rate-limit.jpg" width="375" alt="Instructions for contacting the server operator remain visible while a 30-second GitHub wait disables verification and lookup.">

</details>

### GitHub API rate limit reached

You've used the primary quota. When a countdown ends, **Ready to retry**
appears beside the retry action. Select that action once. The countdown
ending sends no request.
Without a countdown, **wait at least one minute** even if retry is enabled.

You can retry without a token. If you're using anonymous access and want
a higher quota, open **Increase the limit with a GitHub token** below the
retry controls. After [adding a token](#optional-github-token), restart
the server and reload the page. Reloading clears the address and any open
results.

<details>
<summary>Anonymous lookup with two minutes until the quota resets</summary>

<img src="docs/images/primary-rate-limit.jpg" width="736" alt="A two-minute countdown and disabled Retry lookup button appear above the collapsed token setup instructions.">

</details>

### GitHub secondary rate limit

Pause other tools making GitHub requests. Wait for all countdowns to end,
then retry only the failed request. Repo Pulse never retries automatically.
After three failed retries, **Stop retrying** means you should investigate
other GitHub traffic before sending another request, even if the
primary limit changes.

<img src="docs/images/rate-limit.jpg" width="736" alt="Secondary rate limit with 75 seconds remaining, a local retry time and disabled request buttons.">

<details>
<summary>How overlapping waits work and which button to use</summary>

When GitHub gives no timing for a secondary limit, Repo Pulse starts with
one minute. Consecutive secondary limits double the previous secondary
delay up to 15 minutes. Longer waits from GitHub always take precedence.
A later primary reset can extend the current countdown without increasing
the next secondary delay.

The running server enforces rate limits across tabs and reloads. Cached
results remain available. A late limit still applies after an address edit
or token check. Once traffic is under control and the wait ends, follow
the action for your latest request. After editing the address, select
**Check pulse** for the current repository. For a timed failure,
**API details (original response)** preserves the message from the failed
request. Follow the updated steps above it when the countdown ends.

| Failed request | After the wait | After a stop and the wait |
| --- | --- | --- |
| Summary | **Retry lookup** | **Check pulse** |
| Token check | **Retry verification** | **Check authentication** |
| Issue closure | **Retry issue details** | **Show issue closure times** |
| Release frequency | **Retry release details** | **Show release frequency** |

<img src="docs/images/repeated-rate-limit.jpg" width="375" alt="The stop message shows 24 seconds remaining and asks the user to investigate traffic before another lookup.">

</details>

### Check repository permissions

Confirm that the repository opens while signed out. If you're anonymous
and still blocked, check the URL with the owner. If using a token, check
the read permission named on the dashboard or [try anonymously](#check-your-github-token).
After repeated sign-in failures, wait before trying again.

If GitHub requires single sign-on (SSO), sign in through your organization
and authorize the token in GitHub settings. Contact your administrator if
access remains blocked.

<details>
<summary>Verified token with insufficient repository permissions</summary>

<img src="docs/images/verified-access-denied.jpg" width="375" alt="GitHub accepted the token but denied access to Pull requests. Check read access or try anonymously.">

</details>

### Partial results

If only the closed PR request times out, disconnects or encounters a
server error, you can keep using the other cards. Select **See recovery steps**
to jump to **Pull requests**. Invalid tokens, access failures and rate
limits still block the entire summary.

**Keep the dashboard tab open during a service wait.** Reloading clears
the uncached cards. Repeating the lookup early can return HTTP 502.

<img src="docs/images/partial-results.jpg" width="736" alt="The summary shows a service wait for closed PRs. The latest release and open issues remain visible.">

<details>
<summary>How to refresh the summary or retry just one section</summary>

For a GitHub outage, check [GitHub Status](https://www.githubstatus.com/).
Once service recovers and the countdown ends, select **Check pulse**.

<img src="docs/images/partial-recovery.jpg" width="736" alt="The Closed PRs unavailable panel links to GitHub Status. The open PR count stays visible.">

If only issue or release details fail, follow that card's instructions.
If the card offers **Retry issue details** or **Retry release details**,
fix the problem and wait for any countdown to end. Then select that
button to keep the other results visible.

A [repository rename or legal restriction](#other-messages) hides the
retry button. If you see **Stop retrying**, follow the
[secondary limit instructions](#github-secondary-rate-limit) before
using **Show issue closure times** or **Show release frequency** again.

![GitHub denied read access to Issues. The dashboard offers a retry for that section while release results remain visible.](docs/images/maintenance-recovery.jpg)

</details>

### GitHub service delays

Check [GitHub Status](https://www.githubstatus.com/) and wait for service
to recover. A **Service wait** pauses requests on the current page.
The running server enforces it for the failed operation across tabs and
reloads, including after a verified rename. If a rate limit also applies,
wait for both timers and follow any stop instructions. **Service wait
ended** confirms that the delay has elapsed. Check that GitHub has
recovered before retrying the affected request manually.

### Other messages

- **Check the repository address** — Select **Edit repository** to correct the name or **Find a repository on GitHub** to look up its URL.
- **Repository not found** — Select **Edit repository** and paste the public GitHub URL. Missing, private and internal repositories share the same 404.
- **Repository name changed** — Confirm the new public name, select **Edit repository**, enter the new address and select **Check pulse**.
- **Connection timed out** or **Check your connection** — Check access to `api.github.com`, including your network, VPN and firewall.
- **Request timed out** or **Unexpected response for this repository URL** — Check GitHub Status and the repository address. Retry after service recovers and any wait ends.
- **Unexpected GitHub response** — Check GitHub Status. Select **Retry verification** once service recovers and any wait ends.
- **GitHub denied token verification** — Check your personal access token and account restrictions.
- **Check certificate trust** — Check the server clock and [HTTPX certificate settings](https://www.python-httpx.org/advanced/ssl/). Ask your administrator for approved authorities, keep TLS verification enabled and restart with `make run`.
- **Access restricted for legal reasons** — An upstream service reported HTTP 451. Check access policy with your administrator. Retrying won't lift the restriction.
- **Could not reach Repo Pulse** — Run `make run` in the project root. For **Could not display this summary**, reload and try again.

## Optional GitHub token

A [personal access token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)
raises the primary request limit. Repo Pulse still shows only public repositories.
If a token error interrupted a lookup, [keep the current results](#check-your-github-token)
by following the recovery steps before reloading.

1. Stop the server. If you don't have a `.env` file, copy [`.env.example`](.env.example) to `.env` in the project root.
2. Replace `value` in `GITHUB_TOKEN=value` with your token. Leave no spaces around `=`. Keep it out of Git and the dashboard.
3. Restart with `make run`, reload the page and open **Connection**. **Token configured** means the server found a value. A cached lookup can show this status without checking the token.
4. Select **Check authentication**. **Token verified** means GitHub accepted the token at the last account check. Check again after replacing it.
5. Enter the repository address and select **Check pulse**.

You can export `GITHUB_TOKEN` in your shell instead. **Even a blank assignment
in `.env` overrides the shell.** For anonymous access, clear both values,
restart and reload.

**Cannot load .env** — Use a readable UTF-8 file with at most one
assignment. Blank lines and full-line comments are fine. Remove other
settings, inline comments and shell expressions. Check the [token file syntax](docs/adr/0025-safe-token-startup.md#decision)
for allowed characters, quotes and the optional `export` prefix. Run `make run` again.

## API and tests

With the server running, try these requests in a second terminal.

```sh
curl http://localhost:8000/api/health
curl http://localhost:8000/api/auth/status
curl http://localhost:8000/api/repo/psf/requests
```

Health returns `{"status":"ok"}`. Token status returns `configured` or
`anonymous`. Both checks run locally. The repository lookup can contact
GitHub, as can token verification and maintenance requests.

<details>
<summary>Maintenance endpoints and example responses</summary>

```sh
curl http://localhost:8000/api/maintenance/psf/requests/issues
curl http://localhost:8000/api/maintenance/psf/requests/releases
```

Open the [interactive API docs](http://localhost:8000/docs) and expand
**GET /api/repo/{owner}/{repo}**. Compare the HTTP 200 examples for
available, disabled and temporarily unavailable PR data. Partial results
can include `Retry-After`. The 502 examples distinguish rejected tokens
from upstream failures. The 503 examples cover primary and secondary limits.

</details>

Repo Pulse v3.0.0 adds two HTTP 502 error codes and changes how
`make run` reads token files. See the [release notes](docs/releases/v3.0.0.md#before-upgrading),
[API reference](docs/specs/api.md) and [OpenAPI schema](http://localhost:8000/openapi.json).
For changes since v1, see the [v2.0.0 notes](docs/releases/v2.0.0.md#breaking-api-changes).

### Run the tests

```sh
make test
make browser-install
make browser-test
```

Both suites run offline with simulated GitHub responses after installation.
Run `make browser-install` once and whenever the [Playwright pin](requirements-browser.txt)
changes. Pull requests into `main` require [Python tests](.github/workflows/ci.yml),
including Chromium, and [CodeQL](.github/workflows/codeql.yml). CodeQL scans
Python, JavaScript and GitHub Actions with read-only permissions on PRs.
First-time contributors may need a maintainer to approve the run.
[The dependency policy](docs/adr/0026-dependency-documentation.md) describes how
the documentation check handles dependency updates.

## Project docs

[Project goal](docs/GOAL.md) · [Specs](docs/specs/index.md) · [Architecture decisions](docs/adr/index.md) · [OKF documentation](docs/index.md) · [Security reporting](SECURITY.md) · [MIT license](LICENSE)

Repo Pulse started with [claude-okf-repo-kit](https://github.com/lilabrooks/claude-okf-repo-kit)
and was built primarily with Claude Code. Codex contributed to the GitHub client,
error recovery, visibility checks, tests, CI, and documentation.
