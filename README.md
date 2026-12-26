# Repo Pulse

[![CI](https://github.com/lilabrooks/repo-pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/lilabrooks/repo-pulse/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](#requirements)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)](docs/adr/0001-python-web-stack.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

[![Claude Code](https://img.shields.io/badge/built%20with-Claude%20Code-5D3FD3)](CLAUDE.md)
[![OKF](https://img.shields.io/badge/docs-OKF%200.1-blue)](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md)
[![Specs + ADRs](https://img.shields.io/badge/specs%20%2B%20ADRs-included-00AA77)](docs/)

Vital signs for any public GitHub repository. Enter `owner/repo` and get stars,
open issues vs. open pull requests, the latest release, 30-day commit activity,
and a computed pulse verdict — one page instead of six GitHub tabs.

Local-only by design: a FastAPI backend consuming the GitHub REST API v3, a
hand-written static dashboard, a 5-minute in-memory cache. No database, no
accounts, no Node toolchain.

## Requirements

- Python 3.12+ (invoked as `python3`)
- `make`
- Internet access to reach `api.github.com` (the test suite needs none)

## Quickstart

```console
git clone <url-of-this-repo> repo-pulse
cd repo-pulse
make run
```

The first run creates `.venv/` and installs the four dependencies (FastAPI,
uvicorn, httpx, pytest), then serves the app on port 8000:

- Dashboard: open <http://localhost:8000> and enter a repository. The form
  accepts `owner/repo`, `github.com/owner/repo`, or a full
  `https://github.com/owner/repo` URL (extra path, query, and a trailing `.git`
  are stripped). A non-GitHub URL is rejected with a hint, since repository data
  comes from the GitHub REST API only.
- Health check: `curl http://localhost:8000/api/health` returns
  `{"status":"ok"}`.
- Summary API: `curl http://localhost:8000/api/repo/psf/requests` returns the
  JSON the dashboard renders (contract in [docs/specs/api.md](docs/specs/api.md)).

## Tests

```console
make test
```

The suite is fully offline: every GitHub interaction is mocked through
`httpx.MockTransport`, so it passes with no network and no token.
The same test, compile, and OKF mapping checks run in GitHub Actions on pushes
to `main` and pull requests.

## Higher rate limits (optional)

Anonymous GitHub API access allows 60 requests/hour per IP, and one uncached
dashboard query costs four. A token raises the limit to 5,000/hour:

```console
cp .env.example .env    # git-ignored; never commit a real token
# edit .env and set GITHUB_TOKEN=<your token>
make run                # loads .env when present
```

Exporting `GITHUB_TOKEN` in your shell works too. Either way, repeat queries
for the same repository are answered from the in-memory cache for 5 minutes
and cost no GitHub calls.

## Recovering from GitHub API errors

- **Rejected token (502).** Replace or remove `GITHUB_TOKEN` wherever you set
  it. Check both `.env` and your shell, then restart with `make run`.
- **Quota exhausted (503).** Wait until the displayed UTC reset time when
  available. If you are using anonymous access, the dashboard also explains
  how to set a token for a higher limit.
- **Secondary rate limit (503).** Wait for the interval shown before trying
  again. If GitHub gives no usable timing, wait at least one minute. If you
  see two deadlines, use the later one.

## The pulse verdict

| Verdict | Meaning |
|---|---|
| `active` | pushed within the last 7 days |
| `quiet` | pushed within the last 90 days |
| `dormant` | no push in over 90 days, or never pushed (empty repository) |
| `archived` | repository is archived and read-only — overrides the others |

Unknown or private repositories return 404. The dashboard shows errors inline.

## Project layout

| Path | Contents |
|---|---|
| `app/` | FastAPI backend: routes, GitHub client, TTL cache, pulse verdict |
| `static/` | the dashboard — hand-written HTML/CSS/JS, no build step |
| `tests/` | offline pytest suite |
| `docs/GOAL.md` | goal, success criteria, milestone backlog |
| `docs/specs/` | API and frontend contracts |
| `docs/adr/` | architecture decision records |

## License

MIT. See [LICENSE](LICENSE).

## Origins

This repository was scaffolded from the
[claude-okf-repo-kit](https://github.com/lilabrooks/claude-okf-repo-kit) — the
OKF workflow starter that provides `CLAUDE.md`, the `docs/` knowledge bundle
(goal, specs, ADRs, log), and the `.claude/` hooks. Everything under `app/`,
`static/`, and `tests/` was built on top of that scaffold.

One notable enhancement beyond the original milestones: the dashboard input
parser (`static/app.js`) was widened to accept full GitHub URLs and
`github.com/owner/repo`, not just a bare `owner/repo` slug — it strips the
scheme, a leading `www.`, the `github.com` host, a trailing `.git`, and any
extra path/query/fragment before calling the API, and rejects non-GitHub hosts
with a clear message. Extending that to resolve arbitrary project homepages
(e.g. a product landing page) to their repository is captured as a proposed,
unimplemented scope change in
[docs/adr/0003](docs/adr/0003-homepage-to-repo-resolution.md).

Repo Pulse was built primarily with Claude Code. Codex assisted with licensing,
dependency pinning, Dependabot, CI, badges, and repository metadata.
