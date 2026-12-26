"""Repo Pulse backend: JSON API plus the static dashboard."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import cache, github, pulse

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="Repo Pulse")


@app.get("/api/health")
def health() -> dict:
    """Liveness check per docs/specs/api.md."""
    return {"status": "ok"}


def _rate_limit_guidance(error: github.RateLimited) -> str:
    kind = "secondary" if error.secondary else "API"
    detail = f"GitHub {kind} rate limit exceeded."
    if error.retry_after:
        unit = "second" if error.retry_after == 1 else "seconds"
        delay = f"{error.retry_after} {unit}"
        if error.reset_at:
            detail += (
                f" Wait at least {delay} and until {error.reset_at:%Y-%m-%d %H:%M:%S UTC},"
                " whichever is later."
            )
        else:
            detail += f" Wait at least {delay} before retrying."
    elif error.reset_at:
        detail += f" Try again after {error.reset_at:%Y-%m-%d %H:%M:%S UTC}."
    elif error.secondary:
        detail += " Wait at least 1 minute before retrying."
    else:
        detail += " Try again later."
    if not error.secondary and not error.authenticated:
        detail += (
            " For a higher limit, set GITHUB_TOKEN in .env or your shell environment"
            " and restart Repo Pulse with `make run`."
        )
    return detail


@app.get("/api/repo/{owner}/{repo}")
def repo_summary(owner: str, repo: str) -> dict:
    """Normalized repository summary per docs/specs/api.md (cached, ADR 0002)."""
    key = f"{owner}/{repo}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    try:
        summary = github.fetch_summary(owner, repo)
    except github.RepoNotFound:
        raise HTTPException(status_code=404, detail="repository not found")
    except github.RateLimited as error:
        raise HTTPException(status_code=503, detail=_rate_limit_guidance(error))
    except github.BadCredentials:
        raise HTTPException(
            status_code=502,
            detail=(
                "GitHub rejected GITHUB_TOKEN. Replace or remove it in .env or "
                "your shell environment, then restart Repo Pulse with `make run`."
            ),
        )
    summary["pulse"] = pulse.verdict(summary)
    cache.put(key, summary)
    return summary


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
