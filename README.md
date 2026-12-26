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

*Both screenshots show the running app with fictional GitHub data.*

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
- **Repeat lookups** — Each new summary takes four GitHub REST API calls.
  Repo Pulse caches the summary in memory for five minutes. Repeating the
  same query during that time uses no additional requests.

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

For a higher primary request limit, export `GITHUB_TOKEN` in your shell or
copy `.env.example` to `.env` if you don't already have one. Set `GITHUB_TOKEN`
there, then restart with `make run`. Keep the token out of Git.

Repo Pulse checks visibility on each fresh lookup, even with a token. A cached
public summary can remain visible for up to five minutes after a visibility change.

## Error recovery

![Sample secondary rate limit error advising the user to wait at least 75 seconds before retrying](docs/images/rate-limit.jpg)

- **Repository not found (404).** Select **Edit repository** and paste the
  public GitHub URL. Missing, private, and internal repositories get the same
  message.
- **Access denied (403).** Check that you can open the repository while
  signed out. If you use a token, check the read permission named in the
  message or remove the token and restart with `make run` for anonymous access.
- **Rejected token (502).** Replace or remove `GITHUB_TOKEN` in `.env` or your
  shell, then restart with `make run`.
- **Quota exhausted (503).** Wait until the displayed UTC reset time if
  available. For anonymous requests, you can also set a token for a higher limit.
- **Secondary rate limit (503).** Wait for the interval shown. If GitHub omits
  timing information, wait at least one minute. If two deadlines apply, use
  the later one.
- **GitHub service error or timeout (502 or 504).** Check [GitHub Status](https://www.githubstatus.com/)
  for an incident. Wait for any delay shown, then select **Check pulse** again.
- **Connection or response problem (502).** For connection errors, check that
  your network can reach `api.github.com`. For an unexpected response, verify
  the public repository URL and try again.

Retries are manual. Repo Pulse only caches successful lookups.

## API and tests

With the server running, try these commands in another terminal.

```sh
curl http://localhost:8000/api/health
curl http://localhost:8000/api/repo/psf/requests
```

The health endpoint returns `{"status":"ok"}`. The summary endpoint returns
the [JSON used by the dashboard](docs/specs/api.md).

Run `make test` from the repository root. After dependencies are installed,
the tests run offline using `httpx.MockTransport`. On pull requests and pushes
to `main`, GitHub Actions checks dependency compatibility, verifies that Git
ignores `.env`, runs the tests, compiles the Python sources and checks the
documentation mappings. Manual runs compare the selected commit with its first parent.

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
