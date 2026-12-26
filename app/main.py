"""Repo Pulse backend: JSON API plus the static dashboard."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import cache, github, pulse

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="Repo Pulse")


@app.get("/api/health")
def health() -> dict:
    """Liveness check per docs/specs/api.md."""
    return {"status": "ok"}


def _delay(seconds: int) -> str:
    return f"{seconds} second" if seconds == 1 else f"{seconds} seconds"


def _rate_limit_guidance(error: github.RateLimited) -> str:
    kind = "secondary" if error.secondary else "API"
    detail = f"GitHub {kind} rate limit exceeded."
    if error.retry_after:
        delay = _delay(error.retry_after)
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


def _error(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": code, "detail": detail})


@app.get("/api/repo/{owner}/{repo}", response_model=dict)
def repo_summary(owner: str, repo: str) -> dict | JSONResponse:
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
    except github.AccessDenied as error:
        detail = (
            "GitHub denied access. Open the repository while signed out "
            "to confirm it is public."
        )
        if error.permission:
            detail += (
                f" Verify that GITHUB_TOKEN has read access to {error.permission}."
                " To try without a token, remove it from .env or your shell "
                "and restart with `make run`."
            )
        else:
            detail += " If access is still blocked, contact the repository owner."
        return _error(403, "access_denied", detail)
    except github.GitHubUnavailable as error:
        action = "try again later"
        if error.retry_after:
            action = f"wait at least {_delay(error.retry_after)} before retrying"
        return _error(
            502,
            "github_unavailable",
            f"GitHub returned a server error. Check GitHub Status and {action}.",
        )
    except github.GitHubTimeout:
        return _error(
            504,
            "github_timeout",
            "GitHub took too long to respond. Check GitHub Status and try again later.",
        )
    except github.ConnectionFailed:
        return _error(
            502,
            "github_connection",
            "Could not reach GitHub. Check your internet connection and access to "
            "api.github.com, then try again.",
        )
    except github.UnexpectedResponse:
        return _error(
            502,
            "github_response",
            "GitHub returned an unexpected response. Check the public repository "
            "URL and try again.",
        )
    summary["pulse"] = pulse.verdict(summary)
    cache.put(key, summary)
    return summary


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
