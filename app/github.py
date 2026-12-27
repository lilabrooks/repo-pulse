"""GitHub REST v3 consumption: fetch and normalize a repository summary.

All network access goes through the httpx.Client built by make_client(), so
tests inject an httpx.MockTransport and the suite runs fully offline.
"""

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime, parsedate_to_datetime

import httpx

from app import cooldown

API_ROOT = "https://api.github.com"
USER_AGENT = "repo-pulse (local dashboard)"
ACTIVITY_WINDOW_DAYS = 30


class GitHubError(Exception):
    """A GitHub failure with a safe recovery path in the API."""


class RepoNotFound(GitHubError):
    """The repository does not exist or is not public."""


class RateLimited(GitHubError):
    """Retry hints for a throttled request, without the credential or body."""

    def __init__(self, wait: cooldown.Wait, authenticated: bool):
        super().__init__("GitHub rate limit")
        self.secondary = wait.secondary
        self.authenticated = authenticated
        self.wait_seconds = wait.seconds
        self.attempts = wait.attempts
        self.stop = wait.stop
        self.retry_after = wait.seconds
        self.reset_at = None
        self.reset_elapsed = False

    @classmethod
    def from_response(cls, response: httpx.Response, *, secondary: bool):
        delay = _positive_seconds(response.headers.get("Retry-After"))
        reset = None
        now = _response_time(response)
        if response.headers.get("X-RateLimit-Remaining") == "0":
            reset = _positive_seconds(response.headers.get("X-RateLimit-Reset"))
        minimum = max((reset or 0) - now, delay or 0) or None
        wait = cooldown.record(secondary, minimum)
        error = cls(wait, "Authorization" in response.request.headers)
        # Keep both upstream hints when they explain the actual wait.
        if wait.secondary == secondary and wait.seconds == (minimum or (60 if secondary else None)):
            error.retry_after = delay
            if reset and reset > now:
                error.reset_at = datetime.fromtimestamp(reset, UTC)
            error.reset_elapsed = bool(reset and reset <= now)
        return error


def _guard(request: httpx.Request) -> None:
    wait = cooldown.active()
    if wait:
        raise RateLimited(wait, "Authorization" in request.headers)


class BadCredentials(GitHubError):
    """GitHub rejected the configured GITHUB_TOKEN (401)."""


class MalformedToken(BadCredentials):
    """The configured token cannot be sent safely."""


class AuthenticationRequired(GitHubError):
    """GitHub declined a request that had no Authorization header."""


class AccessDenied(GitHubError):
    """A non-throttling 403, with a read permission hint for token users."""

    def __init__(self, response: httpx.Response, permission: str | None):
        super().__init__(permission)
        self.authenticated = "Authorization" in response.request.headers
        sso = response.headers.get("X-GitHub-SSO", "").partition(";")[0]
        self.sso_required = self.authenticated and sso.strip().lower() == "required"
        self.permission = permission if self.authenticated else None
        if self.permission:
            # Composite or alternative permission sets cannot safely be reduced
            # to a single recommendation. Keep the endpoint's read hint instead.
            accepted = response.headers.get("X-Accepted-GitHub-Permissions", "")
            self.permission = {
                "metadata=read": "Metadata",
                "pull_requests=read": "Pull requests",
                "contents=read": "Contents",
            }.get(accepted.strip().lower(), self.permission)


class GitHubUnavailable(GitHubError):
    """GitHub reported a server error."""

    def __init__(self, retry_after: int | None):
        super().__init__(retry_after)
        self.retry_after = retry_after


class GitHubTimeout(GitHubError):
    """The request to GitHub timed out."""

    def __init__(self, *, connecting: bool = False):
        super().__init__()
        self.connecting = connecting


class ConnectionFailed(GitHubError):
    """The request could not reach GitHub."""


class UnexpectedResponse(GitHubError):
    """Unexpected HTTP status or unusable response from GitHub."""


def valid_repository(owner: str, repo: str) -> bool:
    """Both path segments must survive URL parsing unchanged."""
    return (
        re.fullmatch(r"[A-Za-z0-9_-]{1,255}", owner) is not None
        and re.fullmatch(r"[A-Za-z0-9._-]{1,255}", repo) is not None
        and repo not in {".", ".."}
    )


def _validate_text(value: object) -> None:
    # JSON escapes can decode to lone surrogates that cannot be served as UTF-8.
    if value is not None and (not isinstance(value, str) or re.search(r"[\ud800-\udfff]", value)):
        raise UnexpectedResponse()


def _validate_timestamp(value: object) -> None:
    if value is None:
        return
    if not isinstance(value, str) or value[10:11] != "T":
        raise UnexpectedResponse()
    try:
        stamp = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        raise UnexpectedResponse() from None
    if stamp.tzinfo is None:
        raise UnexpectedResponse()


def _validate_metadata(info: dict) -> None:
    """Check fields used by the verdict, cache and dashboard before more requests."""
    full_name, url = info.get("full_name"), info.get("html_url")
    if not isinstance(full_name, str) or not isinstance(url, str) or not url.startswith("https://github.com/"):
        raise UnexpectedResponse()
    owner, _, repo = full_name.partition("/")
    if not valid_repository(owner, repo):
        raise UnexpectedResponse()
    if not url.isascii() or url.lower() != f"https://github.com/{full_name.lower()}":
        raise UnexpectedResponse()
    for field in ("stargazers_count", "forks_count", "subscribers_count", "open_issues_count"):
        count = info.get(field)
        if type(count) is not int or not 0 <= count < 2**53:
            raise UnexpectedResponse()
    if not isinstance(info.get("archived", False), bool):
        raise UnexpectedResponse()
    _validate_text(info.get("description"))
    license_info = info.get("license")
    if license_info is not None:
        if not isinstance(license_info, dict):
            raise UnexpectedResponse()
        _validate_text(license_info.get("spdx_id"))
    _validate_timestamp(info.get("pushed_at"))


def token_configured() -> bool:
    return bool(os.environ.get("GITHUB_TOKEN"))


def make_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        # Reject copy/paste mistakes before httpx encodes the Authorization header.
        if not re.fullmatch(r"[!-~]+", token):
            raise MalformedToken()
        # Optional: raises the GitHub rate limit (ADR 0002). Env-only, never tracked.
        headers["Authorization"] = f"Bearer {token}"
    return httpx.Client(
        base_url=API_ROOT, headers=headers, timeout=10, transport=transport,
        event_hooks={"request": [_guard]},
    )


def _response_time(response: httpx.Response) -> int:
    """Compare absolute quota resets with GitHub's own clock when possible."""
    date = response.headers.get("Date", "")
    if len(date) == 29 and date.endswith(" GMT"):
        try:
            stamp = parsedate_to_datetime(date)
            if format_datetime(stamp, usegmt=True) == date and stamp.year >= 1970:
                return int(stamp.timestamp())
        except (ValueError, OverflowError):
            pass
    return int(datetime.now(UTC).timestamp())


def _positive_seconds(value: str | None) -> int | None:
    # Bound untrusted numbers before conversion, including UTC epoch seconds.
    if value and re.fullmatch(r"[0-9]{1,10}", value):
        return int(value) or None
    return None


def _secondary_limit_message(response: httpx.Response) -> bool:
    try:
        body = response.json()
    except (ValueError, RecursionError):
        return False
    message = body.get("message") if isinstance(body, dict) else None
    return isinstance(message, str) and "secondary rate limit" in message.lower()


def _checked(response: httpx.Response, permission: str | None) -> httpx.Response:
    path = response.request.url.path
    if response.status_code == 404:
        raise RepoNotFound(path)
    if response.status_code == 401:
        if "Authorization" not in response.request.headers:
            raise AuthenticationRequired(path)
        raise BadCredentials(path)
    if response.status_code in (403, 429):
        exhausted = response.headers.get("X-RateLimit-Remaining") == "0"
        secondary = _secondary_limit_message(response)
        throttled = response.status_code == 429 or "Retry-After" in response.headers
        if exhausted or secondary or throttled:
            raise RateLimited.from_response(response, secondary=secondary or not exhausted)
        raise AccessDenied(response, permission)
    if response.is_server_error:
        raise GitHubUnavailable(_positive_seconds(response.headers.get("Retry-After")))
    if not response.is_success:
        raise UnexpectedResponse()
    return response


def _repository_get(
    client: httpx.Client,
    path: str,
    suffix: str = "",
    aliases: tuple[str, ...] = (),
    **params,
) -> httpx.Response:
    """Follow at most three redirects, always rebuilding URLs on the trusted client."""
    visited = set()
    for _ in range(4):
        if path in visited:
            raise UnexpectedResponse()
        visited.add(path)
        try:
            response = client.get(path + suffix, params=params or None, follow_redirects=False)
        except (httpx.InvalidURL, httpx.RemoteProtocolError):
            raise UnexpectedResponse() from None
        if response.status_code not in (301, 302, 303, 307, 308):
            return response
        # Never use the header as a request URL. Discard any new query and
        # preserve the original endpoint and parameters at every hop.
        location = response.headers.get("Location", "").partition("?")[0]
        match = re.fullmatch(
            r"(?:https://api\.github\.com)?"
            r"(/repos/[a-zA-Z0-9_-]{1,255}/[a-zA-Z0-9_.-]{1,255}|/repositories/[1-9][0-9]{0,19})"
            + re.escape(suffix),
            location,
        )
        if not match or match[1].rsplit("/", 1)[1] in (".", ".."):
            raise UnexpectedResponse()
        path = match[1]
        # Only the initial metadata lookup can establish a new repository.
        if suffix and path not in aliases:
            raise UnexpectedResponse()
    raise UnexpectedResponse()


def _json(response: httpx.Response) -> object:
    try:
        return response.json()
    except (ValueError, RecursionError):
        # Includes malformed UTF-8, oversized integers and excessive nesting.
        raise UnexpectedResponse() from None


def _item_count(response: httpx.Response) -> int:
    data = _json(response)
    if not isinstance(data, list):
        raise UnexpectedResponse()
    return len(data)


def _open_pr_count(client: httpx.Client, path: str, aliases: tuple[str, ...]) -> int:
    """Count open PRs via the per_page=1 Link-header trick (no search API)."""
    response = _repository_get(client, path, "/pulls", aliases, state="open", per_page=1)
    _checked(response, "Pull requests")
    page_count = _item_count(response)
    link = response.headers.get("link", "")
    match = re.search(r'[?&]page=(\d+)>; rel="last"', link)
    if match:
        if len(match.group(1)) > 15:
            raise UnexpectedResponse()
        return int(match.group(1))
    return page_count


def _latest_release(client: httpx.Client, path: str, aliases: tuple[str, ...]) -> dict | None:
    try:
        response = _repository_get(client, path, "/releases/latest", aliases)
        data = _json(_checked(response, "Contents"))
    except RepoNotFound:
        return None  # repo exists but has no releases
    if not isinstance(data, dict):
        raise UnexpectedResponse()
    if not isinstance(data.get("tag_name"), str) or not data["tag_name"].strip():
        raise UnexpectedResponse()
    _validate_text(data["tag_name"])
    _validate_text(data.get("name"))
    _validate_timestamp(data.get("published_at"))
    return {
        "tag": data.get("tag_name"),
        "name": data.get("name"),
        "published_at": data.get("published_at"),
    }


def _commits_last_window(client: httpx.Client, path: str, aliases: tuple[str, ...]) -> int:
    since = datetime.now(UTC) - timedelta(days=ACTIVITY_WINDOW_DAYS)
    response = _repository_get(client, path, "/commits", aliases, since=since.isoformat(), per_page=100)
    if response.status_code == 409:  # empty repository
        return 0
    return _item_count(_checked(response, "Contents"))


@contextmanager
def _client(client: httpx.Client | None = None) -> Iterator[httpx.Client]:
    own_client = client is None
    client = client or make_client()
    try:
        yield client
    except httpx.ConnectTimeout:
        raise GitHubTimeout(connecting=True) from None
    except httpx.TimeoutException:
        raise GitHubTimeout() from None
    except httpx.RequestError:
        raise ConnectionFailed() from None
    finally:
        if own_client:
            client.close()


def verify_token() -> None:
    """Check a personal token without returning or storing user data."""
    with _client() as client:
        response = client.get("/user")
        if response.status_code == 404:
            raise UnexpectedResponse()
        _checked(response, None)
        if response.status_code != 200:
            raise UnexpectedResponse()
        data = _json(response)
        user_id = data.get("id") if isinstance(data, dict) else None
        if type(user_id) is not int or user_id <= 0:
            raise UnexpectedResponse()


def fetch_summary(owner: str, repo: str, client: httpx.Client | None = None) -> dict:
    """Return the normalized summary defined in docs/specs/api.md."""
    with _client(client) as api:
        path = f"/repos/{owner}/{repo}"
        metadata = _checked(_repository_get(api, path), "Metadata")
        info = _json(metadata)
        # A configured token can read non-public repositories (ADR 0006).
        if (
            not isinstance(info, dict)
            or info.get("visibility") != "public"
            or info.get("private") is not False
        ):
            raise RepoNotFound(path)
        _validate_metadata(info)
        path = metadata.request.url.path
        aliases = (f"/repos/{info['full_name']}", f"/repositories/{info.get('id')}")
        open_prs = _open_pr_count(api, path, aliases)
        release = _latest_release(api, path, aliases)
        commits = _commits_last_window(api, path, aliases)
    open_issues = max(0, info["open_issues_count"] - open_prs)
    license_info = info.get("license") or {}
    return {
        "repo": {
            "full_name": info["full_name"],
            "description": info.get("description"),
            "html_url": info["html_url"],
            "stars": info["stargazers_count"],
            "forks": info["forks_count"],
            "watchers": info["subscribers_count"],
            "archived": bool(info.get("archived", False)),
            "license": license_info.get("spdx_id"),
        },
        "issues": {"open_issues": open_issues, "open_prs": open_prs},
        "release": release,
        "activity": {
            "commits_last_30d": commits,
            "last_push": info.get("pushed_at"),
        },
    }
