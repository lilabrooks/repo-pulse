# Repo Pulse

[![CI](https://github.com/lilabrooks/repo-pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/lilabrooks/repo-pulse/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](#quickstart)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](docs/adr/0001-python-web-stack.md)
[![MIT license](https://img.shields.io/badge/MIT-green)](LICENSE)

Repo Pulse is a local Python and FastAPI dashboard for checking activity in public
GitHub repositories. Enter `owner/repo` or a GitHub URL to see when someone last
pushed code, how many issues and pull requests are open, and what shipped most
recently. If a lookup fails, the dashboard helps you correct the repository
address, check access, fix a rejected token, or decide when to retry.

[Quickstart](#quickstart) · [Activity verdicts](#activity-verdicts) · [Error recovery](#error-recovery) · [API reference](docs/specs/api.md)

![Sample dashboard for northstar-labs/trailmap showing an active verdict, 47 recent commits, 31 open issues and 8 open pull requests](docs/images/dashboard.jpg)

*Screenshots show the running app with fictional GitHub data.*

## Quickstart

You'll need Git, Python 3.12 or later (`python3`), `make`, and internet access
for installation and GitHub lookups. You can start without a token.

```sh
git clone https://github.com/lilabrooks/repo-pulse.git
cd repo-pulse
make run
```

Open [localhost:8000](http://localhost:8000), enter `psf/requests`, and select
**Check pulse**. You can also paste `github.com/psf/requests` or a full GitHub
URL such as `https://github.com/psf/requests/issues`.

The first run creates a virtual environment and installs the pinned dependencies.
FastAPI serves the HTML, CSS, and JavaScript directly. Press Ctrl+C to stop it.

## What you can check

- **Activity** — See the last push, up to 100 commits on the default branch
  from the past 30 days, and the latest release.
- **Maintenance** — Compare open issues and open pull requests separately,
  alongside stars, forks, watchers, and the license.
- **Repeat lookups** — A fresh summary normally takes four GitHub REST
  API calls. Following a redirect adds a call for each hop.
  Repo Pulse caches the summary in memory for five minutes. Repeating the
  same query during that time uses no additional GitHub requests, even if
  the capitalization of the owner or repository name changes.

### Activity verdicts

The verdict uses whole days since the last push. The commit count adds context
and does not affect the verdict.

| Verdict | Meaning |
| --- | --- |
| Active | Last push was 0–7 days ago. |
| Quiet | Last push was 8–90 days ago. |
| Dormant | Last push was over 90 days ago, or no push was recorded. |
| Archived | GitHub marks the repository as archived. This overrides the other verdicts. |

## Optional GitHub token

For a higher primary request limit, export `GITHUB_TOKEN` in your shell or set
it in `.env`. If you don't have a local file, copy `.env.example` to `.env`.
Even a blank assignment in `.env` overrides a shell export when you start the server
with `make run`. After a change, stop the server with Ctrl+C and restart it
with `make run`. Keep the token out of Git and the browser.
[GitHub's token guide](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)
explains how to create or replace a personal access token.

**Token configured** means the server found a value. Select **Verify token**
to check it with GitHub. **Token verified** confirms that GitHub accepted
the token at the last account check. After replacing a token, verify again.
The page cannot detect a swap between two configured tokens.
A repository can still require additional
permissions. With no token, the dashboard shows **Anonymous** and verification
uses no GitHub requests. A failed lookup can also detect token removal.
An unrelated failure keeps **Token invalid** while a token is configured.
Even a cached success can return the badge to **Token configured**.
Only **Verify token** checks the account with GitHub. If you try
to verify during an active server cooldown, Repo Pulse returns the remaining
wait without contacting GitHub. Wait for the countdown to end before retrying.

[See the steps for fixing a rejected token](docs/images/invalid-token.jpg).

Repo Pulse checks visibility on each fresh lookup, even with a token.
If a repository becomes private, the server can still return its earlier
public summary until the five-minute cache entry expires. An open dashboard
keeps showing its last result until you edit the address or run another lookup.

## Error recovery

![Secondary rate limit guidance with a countdown, local retry time and disabled Retry button](docs/images/rate-limit.jpg)

- **Invalid repository (400).** Check the owner and repository name. Use
  `owner/repo` or paste the public GitHub URL, then select **Check pulse**.
- **Repository not found (404).** Select **Edit repository** and paste the
  public GitHub URL. Missing, private, and internal repositories get the same
  message.
- **Access denied (403).** For a lookup, open the repository while signed
  out and check any read permission named in the message. If GitHub denied
  token verification, confirm you used a personal access token and review
  its access restrictions. After several failed authentication attempts,
  wait before retrying. If GitHub requires single sign-on, sign in to your
  organization and check the token's SSO authorization in GitHub settings.
- **Invalid token (502).** Check for extra spaces, a bad paste, expiration or
  revocation. Replace `GITHUB_TOKEN` in `.env` or your shell, or remove it from
  both for anonymous access. Restart with `make run`, select **Verify token**,
  then select **Check pulse** to repeat the lookup.
- **Authentication required (502).** No token was sent. Check the public
  repository URL or configure a personal access token.
- **Quota exhausted (503).** Wait until the countdown ends. The local time
  shows when to retry. GitHub can specify a minimum wait without giving a
  quota reset time. If there’s no countdown, wait at least one minute
  before retrying. This is a precaution. The button stays available
  because the server has no reliable deadline to enforce.
  If you hit the limit while anonymous, you can set `GITHUB_TOKEN`
  for a higher limit. Restart with `make run`, then **reload the dashboard**
  to pick up the new configuration before checking the repository again.
- **Secondary rate limit (503).** Pause other tools using GitHub and wait for
  the countdown. Without timing information the first wait is one minute.
  Repeated limits double the wait up to 15 minutes. Longer GitHub deadlines
  always take precedence. After three failed retries, stop and investigate
  other GitHub traffic. Once that traffic is under control and the wait
  has ended, select **Check pulse** or **Verify token** once.
- **GitHub service error or timeout (502 or 504).** Check [GitHub Status](https://www.githubstatus.com/)
  for an incident. Wait for the service to recover and any countdown to end,
  then select **Retry lookup** or **Retry verification**.
  If establishing the connection timed out, also check whether your network,
  VPN or firewall can reach `api.github.com`.
- **Connection problem (502).** Check that your network can reach
  `api.github.com`, then retry.
- **Unexpected GitHub response (502).** Check GitHub Status. For a lookup,
  also confirm the public repository URL. Repo Pulse discards unusable
  summaries so a manual retry can fetch fresh data. For a token check,
  select **Retry verification** when GitHub recovers.
- **Could not display this summary.** The dashboard received data it
  couldn't display. Reload the page and check the repository again.

**Retry lookup** and **Retry verification** repeat only the named action.
The running server shares GitHub rate limits across tabs. Reloading the
page can clear the display, but an early request returns the remaining wait
without contacting GitHub. Cached results and local token status remain
available. Restarting the server clears its in-memory state.
When a wait applies, the dashboard shows a countdown and a local deadline.
A delayed limit from an earlier lookup can pause requests while the page
keeps the current error's instructions visible.
If you edit the address during a lookup countdown, select **Check pulse**
when the countdown ends to check the new address. Retries are always manual.
Repo Pulse only caches successful lookups.
For renamed repositories, Repo Pulse follows up to three redirects per
request within the GitHub API and checks the destination's public visibility.
If a redirect fails, paste the current public repository URL.

## API and tests

With the server running, try these commands in another terminal.

```sh
curl http://localhost:8000/api/health
curl http://localhost:8000/api/auth/status
curl http://localhost:8000/api/repo/psf/requests
```

The health endpoint returns `{"status":"ok"}`. The auth status endpoint
reports `configured` or `anonymous` without contacting GitHub. The summary
endpoint returns the [JSON used by the dashboard](docs/specs/api.md).

Run `make test` from the repository root. After dependencies are installed,
the tests run offline using `httpx.MockTransport`. On pull requests and pushes
to `main`, GitHub Actions checks dependency compatibility, verifies that Git
ignores `.env`, runs the tests, compiles the Python sources and checks the
documentation mappings. Manual runs compare the selected commit with its first parent.

The required test job also runs browser tests against the local dashboard
with simulated GitHub responses. Run `make browser-install` for the first
setup and whenever [the Playwright pin](requirements-browser.txt) changes.
It installs Python Playwright and headless Chromium.

```sh
make browser-install
make browser-test
```

The application and `make test` do not need a browser installation.

Pull requests into `main` require both `Python tests` and `CodeQL`. The
[CodeQL workflow](.github/workflows/codeql.yml) scans Python, JavaScript and
GitHub Actions with a read-only token on pull requests, including those from
forks. First-time contributors may need a maintainer to approve the workflow run.

To report a security issue, follow the [private reporting instructions](SECURITY.md).

## Documentation and origins

The [OKF 0.1 documentation](docs/index.md) links the [project goal](docs/GOAL.md),
[API and frontend specs](docs/specs/index.md), and [architecture decisions](docs/adr/index.md).

Repo Pulse started with [claude-okf-repo-kit](https://github.com/lilabrooks/claude-okf-repo-kit)
and was built primarily with Claude Code. Codex contributed to the GitHub client,
error recovery, visibility checks, tests, CI, and documentation.

[MIT license](LICENSE).
