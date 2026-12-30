# Repo Pulse

[![CI](https://github.com/lilabrooks/repo-pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/lilabrooks/repo-pulse/actions/workflows/ci.yml)
[![CodeQL](https://github.com/lilabrooks/repo-pulse/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/lilabrooks/repo-pulse/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](#quickstart)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](docs/adr/0001-python-web-stack.md)
[![MIT license](https://img.shields.io/badge/MIT-green)](LICENSE)

Before you adopt a dependency, use Repo Pulse to assess how actively
its public GitHub project is maintained. Compare release frequency,
issue closure times and contributor activity. See how automated pull
requests (PRs) can skew [merge times](#pull-request-merge-times).

The Python and FastAPI dashboard runs locally without a GitHub token.
If a request fails, it gives separate steps for [rejected tokens](#check-your-github-token),
[rate limits](#github-api-rate-limit-reached) and [outages](#github-service-delays).

[Quickstart](#quickstart) · [Activity verdicts](#activity-verdicts) · [Maintenance](#maintenance) · [Error recovery](#error-recovery) · [Optional GitHub token](#optional-github-token) · [API and tests](#api-and-tests) · [Project docs](#project-docs)

## Quickstart

You need Git, Python 3.12+ (`python3` with `venv`),
`make`, a POSIX shell and internet access.

```sh
git clone https://github.com/lilabrooks/repo-pulse.git
cd repo-pulse
make run
```

The first run creates `.venv` and installs dependencies. Leave the terminal
open while you use the dashboard. Press **Ctrl+C** to stop the server.

1. Open [localhost:8000](http://localhost:8000). Choose **Try psf/requests**, enter `owner/repo` or paste a public GitHub repository URL.
2. Select **Check pulse**. Confirm the project name and compare its latest release with recent pushes and PRs.
3. Select **Show release frequency** or **Show issue closure times** for more detail. Each loads on demand.

**How much can bots affect the median?** In this example, bots opened
40 of 50 closed PRs. The median time to merge was **10 minutes** overall
and **20 days** for PRs opened by user accounts.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.jpg">
  <img src="docs/images/dashboard.jpg" width="788" alt="Repo Pulse compares 43 merges out of 50 closed PRs overall with 3 merges out of 10 PRs opened by user accounts.">
</picture>

*Screenshots show the running app with simulated GitHub responses.*
[Light preview](docs/images/dashboard.jpg) · [Dark preview](docs/images/dashboard-dark.jpg)

The GNOME-inspired dashboard follows your browser’s theme. You don’t
need the GNOME desktop or a frontend build step.

<details>
<summary>Find a project when you only know its description</summary>

Start typing and select **Find a repository on GitHub**. A blank search
opens in a new tab. Repo Pulse keeps your entry in place. Find the project,
paste its URL back into Repo Pulse and select **Check pulse**.

</details>

## Activity verdicts

**Push activity** tells you when the project last received a push.
A project can be **Active** even if its last stable release was years ago.
To judge maintenance, check release dates, issue outcomes and PR merges.

| Verdict | Last push in whole days |
| --- | --- |
| Active | 0–7 days ago |
| Quiet | 8–90 days ago |
| Dormant | Over 90 days ago or no recorded push |
| Unknown | Future date. Check your system clock. |
| Archived | GitHub marks the repository as archived. This overrides push dates. |

Expand **Development · 30 days** for the daily commit chart and contributor
breakdown. **How these metrics are calculated** explains thresholds,
sampling and request costs. Both use data already loaded.

<details>
<summary>Missing releases, disabled issues, unconfirmed licenses and archived projects</summary>

- If GitHub has no latest stable release, select **Read project README** for installation instructions or another release channel. Use **Check GitHub release history** to look for earlier releases.
- If issues are disabled, look beside the tracker for reporting guidance. The closure action stays hidden.
- **License Unconfirmed** means GitHub couldn't identify the license. Use the **GitHub** link by the project name to inspect it.
- For **Archived** projects, check the README and last stable release if available. Expand **View history** for past activity. Issue and release details still load only on request.

</details>

## Maintenance

### Pull request merge times

Check how many PRs merged and when. In the [example PR comparison](docs/images/pr-comparison.jpg),
only three of ten PRs opened by user accounts merged. Those three determine
the 20-day median. It measures time from creation to merge, including drafts.
First review times can differ.

Repo Pulse compares **All authors** with **User accounts** when the
sample mixes user accounts with bots or unknown account types, even
if both medians match. Otherwise, it shows one summary. Maintainers
can open PRs from user accounts, and those accounts can run automation.

Open **How PRs are counted** for the date range and author counts.
**Open PR inactivity** shows the longest time an open PR has gone without
an update. A single draft can set that value. Follow the links to the
live GitHub lists to check individual PRs.

<details>
<summary>How Repo Pulse counts commits, PRs and issues</summary>

- **Commit activity** covers up to 100 default-branch commits over 30 days. Each bar spans 24 hours. A **+** indicates more results. Repo Pulse hides incomplete charts, excludes dates outside the window and flags undated commits included in totals and participation.
- **Top author share** uses commits linked to user accounts. Bots and unlinked commits count separately. A single linked author gets a count alone.
- **Time to merge** uses up to 50 recently updated closed PRs. Only merged PRs affect the median. Both groups exclude merges dated in the future or before creation. Repo Pulse reports these exclusions separately. Conflicting author counts hide the comparison. Conflicting totals hide all closed PR metrics.
- **Issues** cannot show an exact count if PRs are disabled, their count is uncertain or it exceeds the combined total. A missing last page can leave only a minimum PR count. Disabling the issue tracker leaves available PR figures visible.

</details>

### Explore maintenance details

Open issue counts exclude PRs. If Repo Pulse cannot separate the counts,
it shows **Unavailable**. The explanation moves from the calculation notes
to the top of the expanded issue details.

In a second project, three of four sampled issues closed within a week.
Only one was marked completed. The other two were marked duplicate and
not planned. Even a completed label cannot confirm a fix or a first reply.

<img src="docs/images/maintenance.jpg" width="736" alt="Issue closure and release frequency. Median time to close was six days. Four of five sampled stable releases fell within 365 days, with a median interval of 30 days.">

<details>
<summary>How to read issue closures and release intervals</summary>

- **Show issue closure times** samples up to 100 recently updated closed items, excluding PRs and issues with unusable dates. Check the remaining count and closure dates above the median. Only closures within a week get a breakdown by reason, including unknown reasons. A single issue gets an elapsed time without a percentage. If no dates qualify, both metrics are unavailable.
- **Show release frequency** samples up to 100 releases, excluding drafts and prereleases. Two stable releases in 365 days give one gap. When publications share a UTC date, check the distinct dates and expand **Time between publications**. The summary shows the age of the release GitHub marks as latest.

A **partial sample** means more pages exist or some dates were unusable,
such as a closure before creation. Treat a partial annual release count
as a lower bound. Check the sample sizes and date ranges on each card.

</details>

<details>
<summary>Requests and caching</summary>

A fresh summary usually takes five GitHub requests, or three when PRs
are disabled. Each optional section normally takes two more, including
a public visibility check. Simultaneous requests for the same result
on one server share a lookup.

**Checked again** confirms a repeat lookup. **As of** shows when Repo Pulse
collected the data. Expand **Local time & cache** to see that UTC reading
in your browser’s time zone.

The server can reuse successful results for five minutes, even if a
repository becomes private. It skips summaries with a failed closed PR
request or a merge dated before creation. Reopening a loaded section costs
no requests. Editing the address or starting a lookup clears the results.

</details>

## Error recovery

Match the dashboard message to the first action below. A 502 can mean
a rejected token or a GitHub outage. Open **API details** for the server's
explanation when available. Repo Pulse never retries automatically.

| Dashboard message | First action |
| --- | --- |
| [GitHub token error](#check-your-github-token) | Replace the token and restart Repo Pulse, or ask the server operator to do so. |
| [GitHub API rate limit reached](#github-api-rate-limit-reached) | Wait for the primary quota to reset. |
| [GitHub secondary rate limit](#github-secondary-rate-limit) | Pause other GitHub requests and follow the countdown. |
| [Check repository permissions](#check-repository-permissions) | Open the repository while signed out. |
| [Partial results](#partial-results) | Keep the tab open and select **See recovery steps**. |
| [GitHub service error](#github-service-delays) | Check GitHub Status and respect the service wait. |
| [Repository not found](#other-messages) | Check the public URL and select **Edit repository**. |

### Check your GitHub token

**Keep the tab open to preserve your results.** If you don’t run the server,
ask the operator to replace the token and restart Repo Pulse. Never share
tokens. After the restart and any countdowns, open **Connection** and
select **Check authentication**.

<details>
<summary>Run the server? Update or remove the token</summary>

1. Stop the server with **Ctrl+C**. Check the token for extra spaces, expiration or revocation.
2. To stay authenticated, replace `GITHUB_TOKEN` in `.env` or your shell. Even a blank assignment in `.env` overrides the shell. For anonymous access, remove it from both places.
3. Restart with `make run` in the same terminal. When any countdowns end, select **Check authentication** under **Connection**.

</details>

Once you see **Token verified** or **Anonymous**, retry the failed request
manually. A successful token check alone cannot establish repository access.

<details>
<summary>Interpret the check and resume a lookup or a single panel</summary>

- **Last check failed** means Repo Pulse found a formatting error or GitHub rejected the server token. A missing repository or permission error can leave the previous badge in place.
- **Token verified** means GitHub accepted the token. **Anonymous** confirms the server has no token.
- **Authentication required** means the request went out without a token. Confirm the repository is public, then try a [personal access token](#optional-github-token).
- For a failed summary, confirm the repository name and select **Retry lookup**. Editing the address restores **Check pulse**.
- In a failed panel, use **Go to Connection**. After checking, use **Back to Issues** or **Back to Releases** to return. These shortcuts move focus without sending a request. Select **Retry issue details** or **Retry release details** to try again. The other results stay open.

<img src="docs/images/invalid-token.jpg" width="736" alt="Instructions for requesting a server restart and checking authentication, with local token setup collapsed below.">

</details>

<details>
<summary>Invalid token during a rate limit</summary>

Waiting alone won't fix a rejected token. The timer blocks requests while
the repair steps remain visible.

<img src="docs/images/token-during-rate-limit.jpg" width="375" alt="Instructions for contacting the server operator remain visible while a 30-second GitHub wait disables verification and lookup.">

</details>

### GitHub API rate limit reached

You've used the primary quota. When **Ready to retry** appears, select
the retry action once. Without a countdown, **wait at least one minute**
even if retry is enabled. Anonymous users can retry without a token.

<details>
<summary>Switch from anonymous access to a higher quota with a token</summary>

Open **Increase the limit with a GitHub token** below the retry controls.
After [adding a token](#optional-github-token), restart the server and
reload the page. Reloading clears the address and any open results.

<img src="docs/images/primary-rate-limit.jpg" width="736" alt="A two-minute countdown and disabled Retry lookup button appear above the collapsed token setup instructions.">

</details>

### GitHub secondary rate limit

Pause other tools making GitHub requests. Wait for all countdowns to end,
then retry only the failed request. If you see **Stop retrying** after
three failed retries, investigate other GitHub traffic before sending
another request, even if the primary limit changes.

<details>
<summary>How overlapping waits work and which button to use</summary>

<img src="docs/images/rate-limit.jpg" width="736" alt="Secondary rate limit with 75 seconds remaining, a local retry time and disabled request buttons.">

Without timing from GitHub, the first wait lasts one minute. Consecutive
secondary limits double the delay up to 15 minutes. Longer GitHub waits
take precedence. A later primary reset can extend the countdown without
increasing the next secondary delay.

Limits apply across tabs, reloads, address edits and token checks. Cached
results remain available. **API details (original response)** preserves
the earlier message. Once traffic is under control and all timers end,
follow the updated instructions above it. After editing the address,
select **Check pulse** for the current repository.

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

**Keep the dashboard tab open** and select **See recovery steps** to jump
to **Pull requests**. You can still use the other cards. Reloading clears
them. Repeating the lookup during a service wait can return HTTP 502.

<details>
<summary>How to refresh the summary or retry just one section</summary>

If only the closed PR request times out, disconnects or encounters a
server error, Repo Pulse keeps the rest of the summary. Invalid tokens,
access failures and rate limits still block the entire summary.

<img src="docs/images/partial-results.jpg" width="788" alt="The summary shows a service wait for closed PRs. The latest release and open issues remain visible.">

For a GitHub outage, check [GitHub Status](https://www.githubstatus.com/).
Once service recovers and the countdown ends, select **Check pulse**.

<img src="docs/images/partial-recovery.jpg" width="736" alt="The Closed PRs unavailable panel links to GitHub Status. The open PR count stays visible.">

If only issue or release details fail, follow that card's instructions.
After fixing the problem and waiting out any countdown, select **Retry
issue details** or **Retry release details** to keep the other results.

A [repository rename or legal restriction](#other-messages) hides the
retry button. If you see **Stop retrying**, follow the
[secondary limit instructions](#github-secondary-rate-limit) before
using **Show issue closure times** or **Show release frequency** again.

![GitHub denied read access to Issues. The dashboard offers a retry for that section while release results remain visible.](docs/images/maintenance-recovery.jpg)

</details>

### GitHub service delays

Check [GitHub Status](https://www.githubstatus.com/). **Service wait ended**
confirms only that the delay elapsed. Wait for GitHub to recover and any
rate limit timer to end. Follow any stop instructions before retrying.

A **Service wait** pauses requests on the current page. Across tabs and
reloads, the server enforces it for the failed operation, including after
a verified repository rename.

### Other messages

- **Check the repository address** — Select **Edit repository** to correct the name or **Find a repository on GitHub** to look up its URL.
- **Repository not found** — Select **Edit repository** and paste the public GitHub URL. Missing, private and internal repositories share the same 404.
- **Repository name changed** — Confirm the new public name, select **Edit repository**, enter the new address and select **Check pulse**.

<details>
<summary>Connection, verification, certificate, legal and local server errors</summary>

- **Connection timed out** or **Check your connection** — Check access to `api.github.com`, including your network, VPN and firewall.
- **Request timed out** or **Unexpected response for this repository URL** — Check GitHub Status and the repository address. Retry after service recovers and any wait ends.
- **Unexpected GitHub response** — Check GitHub Status. Select **Retry verification** once service recovers and any wait ends.
- **GitHub denied token verification** — Check your personal access token and account restrictions.
- **Check certificate trust** — Check the server clock and [HTTPX certificate settings](https://www.python-httpx.org/advanced/ssl/). Ask your administrator for approved authorities, keep TLS verification enabled and restart with `make run`.
- **Access restricted for legal reasons** — An upstream service reported HTTP 451. Check access policy with your administrator. Retrying won't lift the restriction.
- **Could not reach Repo Pulse** — Run `make run` in the project root. For **Could not display this summary**, reload and try again.

</details>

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
