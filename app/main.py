"""Repo Pulse backend: JSON API plus the static dashboard."""

from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import cache, cooldown, github, pulse

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="Repo Pulse", version="2.0.0")


def _status_doc(description: str, *states: str) -> dict:
    schema = {
        "type": "object",
        "required": ["status"],
        "properties": {"status": {"type": "string", "enum": list(states)}},
    }
    return {"description": description, "content": {"application/json": {"schema": schema}}}


def _error_doc(description: str, *codes: str, retry: bool = False) -> dict:
    fields = {"detail": {"type": "string"}}
    if codes:  # The public-only 404 has just a detail string.
        fields["code"] = {"type": "string", "enum": list(codes)}
    required = list(fields)
    if "secondary_rate_limit" in codes:
        fields["authenticated"] = {"type": "boolean"}
        required.append("authenticated")
        fields["stop"] = {"type": "boolean", "description": "Secondary limits only."}
    response = {"description": description}
    if retry:
        seconds = {"type": "integer", "minimum": 1}
        fields["retry_after_seconds"] = seconds
        response["headers"] = {
            "Retry-After": {"description": "Minimum wait in seconds, when known.", "schema": seconds}
        }
    schema = {"type": "object", "required": required, "properties": fields}
    response["content"] = {"application/json": {"schema": schema}}
    return response


def _github_errors(*, verifying: bool) -> dict:
    gateway_codes = ["invalid_token", "github_unavailable", "github_connection", "github_response"]
    if not verifying:
        gateway_codes.append("authentication_required")
    return {
        403: _error_doc("Check account access and any required SSO authorization.", "access_denied"),
        502: _error_doc(
            "For invalid_token, replace or remove the server token and restart. "
            "For GitHub errors, follow the returned detail before retrying.",
            *gateway_codes, retry=True,
        ),
        503: _error_doc(
            "Wait before retrying. If stop is true, investigate other GitHub traffic first.",
            "primary_rate_limit", "secondary_rate_limit", retry=True,
        ),
        504: _error_doc("Check connectivity and GitHub Status before retrying.", "github_timeout"),
    }


_REPOSITORY_ERRORS = {
    **_github_errors(verifying=False),
    400: _error_doc("Check the owner and repository name.", "invalid_repository"),
    404: _error_doc("Check that the repository address is correct and public."),
    # Path segments are validated by the app (400). A fallback prevents FastAPI
    # from advertising the automatic 422 used for typed request validation.
    "4XX": {"description": "Other HTTP client errors outside the repository lookup."},
}


@app.get("/api/health", responses={200: _status_doc("Server is running.", "ok")})
def health() -> dict:
    """Liveness check per docs/specs/api.md."""
    return {"status": "ok"}


def _delay(seconds: int) -> str:
    return f"{seconds} second" if seconds == 1 else f"{seconds} seconds"


def _rate_limit_guidance(error: github.RateLimited) -> str:
    kind = "secondary" if error.secondary else "API"
    detail = f"GitHub {kind} rate limit exceeded."
    if error.stop:
        return (
            f"{detail} Stop retrying. Three retries have failed."
            f" Investigate other GitHub traffic and wait at least {_delay(error.wait_seconds)}"
            " before making another request."
        )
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
    elif error.reset_elapsed:
        detail += " The reported reset time has passed. Check your clock, wait at least one minute and try again later."
    else:
        detail += " No reliable reset time is available. Wait at least one minute and try again later."
    if error.secondary:
        detail += " Repeated limits can double the wait up to 15 minutes. Longer GitHub waits still apply."
    elif not error.authenticated:
        detail += (
            " For a higher limit, set GITHUB_TOKEN in .env or your shell environment,"
            " restart Repo Pulse with `make run`, then reload the dashboard."
            " Even a blank assignment in .env overrides the shell."
        )
    return detail


def _error(
    status: int, code: str, detail: str, *, wait: int | None = None, **fields
) -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    if wait is not None:
        fields["retry_after_seconds"] = wait
        headers["Retry-After"] = str(wait)
    return JSONResponse(
        status_code=status,
        content={"code": code, "detail": detail, **fields},
        headers=headers,
    )


@app.exception_handler(github.GitHubError)
def github_error(request: Request, error: github.GitHubError) -> JSONResponse:
    """Give verification and repository lookups the same public error contract."""
    verifying = request.url.path == "/api/auth/verify"
    if isinstance(error, github.RepoNotFound):
        return JSONResponse(status_code=404, content={"detail": "repository not found"})
    if isinstance(error, github.RateLimited):
        timing = (
            {"attempts": error.attempts, "stop": error.stop}
            if error.secondary else {"reset_elapsed": error.reset_elapsed}
        )
        return _error(
            503,
            "secondary_rate_limit" if error.secondary else "primary_rate_limit",
            _rate_limit_guidance(error),
            wait=error.wait_seconds,
            authenticated=error.authenticated,
            **timing,
        )
    if isinstance(error, github.BadCredentials):
        malformed = isinstance(error, github.MalformedToken)
        reason = "GitHub rejected GITHUB_TOKEN."
        if malformed:
            reason = "GITHUB_TOKEN contains whitespace or invalid characters."
        return _error(
            502,
            "invalid_token",
            f"{reason} Replace or remove it in .env or your shell environment, "
            "then restart Repo Pulse with `make run`.",
            malformed=malformed,
        )
    if isinstance(error, github.AuthenticationRequired):
        return _error(
            502,
            "authentication_required",
            "GitHub requires authentication for this anonymous request. Check the public "
            "repository URL or configure GITHUB_TOKEN and restart with `make run`.",
        )
    if isinstance(error, github.AccessDenied):
        if error.sso_required:
            return _error(
                403,
                "access_denied",
                "GitHub requires single sign-on (SSO). Sign in to the organization and "
                "check the token's SSO authorization in GitHub settings before retrying.",
                authenticated=True,
                sso_required=True,
            )
        temporary = (
            " If you recently tried invalid credentials several times, GitHub may"
            " temporarily block authentication. Wait before trying again."
        )
        if verifying:
            return _error(
                403,
                "access_denied",
                "GitHub denied verification. Check that GITHUB_TOKEN is a personal access "
                "token and that your account can access the GitHub API." + temporary,
                authenticated=error.authenticated,
            )
        detail = (
            "GitHub denied access. Open the repository while signed out "
            "to confirm it is public."
        )
        if error.permission:
            detail += (
                f" Verify that GITHUB_TOKEN has read access to {error.permission}."
                " To try without a token, remove it from both .env and your shell "
                "and restart with `make run`."
                + temporary
            )
            return _error(
                403,
                "access_denied",
                detail,
                authenticated=True,
                permission=error.permission,
            )
        detail += " If access is still blocked, contact the repository owner."
        return _error(403, "access_denied", detail, authenticated=False)
    if isinstance(error, github.GitHubUnavailable):
        action = "try again later"
        if error.retry_after:
            action = f"wait at least {_delay(error.retry_after)} before retrying"
        return _error(
            502,
            "github_unavailable",
            f"GitHub returned a server error. Check GitHub Status and {action}.",
            wait=error.retry_after,
        )
    if isinstance(error, github.GitHubTimeout):
        if error.connecting:
            return _error(
                504,
                "github_timeout",
                "Connecting to api.github.com timed out. Check your network, VPN or "
                "firewall and GitHub Status, then try again.",
                phase="connect",
            )
        return _error(
            504,
            "github_timeout",
            "GitHub took too long to respond. Check GitHub Status and try again later.",
        )
    if isinstance(error, github.ConnectionFailed):
        return _error(
            502,
            "github_connection",
            "Could not reach GitHub. Check your internet connection and access to "
            "api.github.com, then try again.",
        )
    action = "Check GitHub Status" if verifying else "Check GitHub Status and the public repository URL"
    return _error(
        502,
        "github_response",
        f"GitHub returned an unexpected response. {action} and try again.",
    )


def _auth_state(status: str) -> JSONResponse:
    return JSONResponse({"status": status}, headers={"Cache-Control": "no-store"})


@app.get("/api/auth/status", responses={
    200: _status_doc("Local configuration only. No GitHub request.", "configured", "anonymous"),
})
def auth_status() -> JSONResponse:
    return _auth_state("configured" if github.token_configured() else "anonymous")


@contextmanager
def _service_guard(operation: str):
    remaining = cooldown.service_wait(operation)
    if remaining:
        # A local refusal must never restart the original wait.
        raise github.GitHubUnavailable(remaining)
    try:
        yield
    except github.GitHubUnavailable as error:
        if error.retry_after:
            error.retry_after = cooldown.service_wait(operation, retry_after=error.retry_after)
        raise


@app.post(
    "/api/auth/verify",
    # Keep manual validation below so a missing or incorrect header still returns 400.
    openapi_extra={"parameters": [{
        "name": "X-Repo-Pulse", "in": "header", "required": True,
        "schema": {"type": "string", "enum": ["verify"]}, "example": "verify",
    }]},
    responses={
        200: _status_doc(
            "GitHub accepted the server token or none is configured.", "verified", "anonymous"
        ),
        400: _error_doc(
            "Send only the verification header, without credentials, query or body.",
            "invalid_verification_request",
        ),
        **_github_errors(verifying=True),
    },
)
def verify_auth(request: Request) -> JSONResponse:
    """Check the server's GitHub token. Omit the body, query string and Authorization header."""
    # Reject simple cross-origin form posts and any client-supplied credentials.
    if (
        request.headers.get("X-Repo-Pulse") != "verify"
        or "authorization" in request.headers
        or request.query_params
        or request.headers.get("content-length", "0") != "0"
        or "transfer-encoding" in request.headers
    ):
        return _error(
            400,
            "invalid_verification_request",
            "Use Verify in Repo Pulse. Configure GITHUB_TOKEN only on the server.",
        )
    if not github.token_configured():
        return _auth_state("anonymous")
    started = cooldown.generation()
    with _service_guard("verify"):
        github.verify_token()
    cooldown.succeeded(started)
    return _auth_state("verified")


def _cacheable(result: dict) -> bool:
    sample = result.get("pull_requests", {})
    return not (sample.get("error") or sample.get("inverted"))


def _repository_data(owner: str, repo: str, section: str | None = None) -> dict | JSONResponse:
    """Cache each successful public summary or maintenance section independently."""
    if not github.valid_repository(owner, repo):
        return invalid_repository()
    key = f"{owner}/{repo}".lower()
    if section is not None:
        key += f"/{section}"

    def load() -> dict:
        started = cooldown.generation()
        with _service_guard(key):
            if section is None:
                result = github.fetch_summary(owner, repo)
                result["pulse"] = pulse.verdict(result)
                sample = result["pull_requests"]
                if sample.get("error"):
                    # The closed PR failure is data in a partial 200 response.
                    if delay := sample.get("retry_after_seconds"):
                        cooldown.service_wait(key, retry_after=delay)
                    return result
            else:
                result = github.fetch_maintenance(owner, repo, section)
        cooldown.succeeded(started)
        return result

    result = cache.get_or_load(key, load, cacheable=_cacheable)
    if not _cacheable(result):
        headers = {"Cache-Control": "no-store"}
        wait = result["pull_requests"].get("retry_after_seconds")
        if wait:
            headers["Retry-After"] = str(wait)
        return JSONResponse(result, headers=headers)
    return result


@app.get(
    "/api/repo/{owner}/{repo}", response_model=dict, responses=_REPOSITORY_ERRORS,
    response_description=(
        "Public summary. Open counts can be null and the pulse can be unknown. "
        "Check pull_requests.enabled and pull_requests.error before reading merge statistics."
    ),
)
def repo_summary(owner: str, repo: str) -> dict | JSONResponse:
    """Normalized repository summary per docs/specs/api.md (cached, ADR 0002)."""
    return _repository_data(owner, repo)


@app.get(
    "/api/maintenance/{owner}/{repo}/{section}", response_model=dict,
    response_description="Issue closure or release frequency with sample coverage.",
    responses={
        **_REPOSITORY_ERRORS,
        400: _error_doc(
            "Check the owner and repository name and choose issues or releases.",
            "invalid_repository", "invalid_section",
        ),
    },
)
def maintenance(owner: str, repo: str, section: str) -> dict | JSONResponse:
    """Load one optional maintenance section, either issues or releases."""
    if section not in ("issues", "releases"):
        return _error(400, "invalid_section", "Choose issues or releases.")
    return _repository_data(owner, repo, section)


@app.get("/api/repo/{invalid_path:path}", include_in_schema=False)
@app.get("/api/maintenance/{invalid_path:path}", include_in_schema=False)
def invalid_repository() -> JSONResponse:
    """Handle missing segments or extra separators, including encoded slashes."""
    return _error(400, "invalid_repository", "Check the owner and repository name. Use owner/repo.")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
