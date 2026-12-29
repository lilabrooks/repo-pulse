"""GitHub REST v3 consumption: fetch and normalize a repository summary.

All network access goes through the httpx.Client built by make_client(), so
tests inject an httpx.MockTransport and the suite runs fully offline.
"""

import os
import re
import ssl
from collections import Counter
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime, parsedate_to_datetime
from itertools import pairwise
from statistics import median

import httpx

from app import cooldown

API_ROOT = "https://api.github.com"
USER_AGENT = "repo-pulse (local dashboard)"
ACTIVITY_WINDOW_DAYS = 30
COMMIT_LIMIT = 100
CLOSED_PR_LIMIT = 50
MAINTENANCE_LIMIT = 100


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
        reset_seconds = max(0, (reset or 0) - now)
        wait = cooldown.record(secondary, delay, reset_seconds=reset_seconds)
        error = cls(wait, "Authorization" in response.request.headers)
        # Keep both hints when they explain the actual wait. A reset does
        # not replace the secondary fallback when Retry-After is missing.
        fallback = cooldown.SECONDARY_FALLBACK if secondary else 0
        minimum = max(reset_seconds, delay or fallback) or None
        if wait.secondary == secondary and wait.seconds == minimum:
            error.retry_after = delay
            if reset_seconds:
                error.reset_at = datetime.fromtimestamp(reset, UTC)
                if secondary and delay is None:
                    error.retry_after = fallback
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
                "issues=read": "Issues",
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


class CertificateFailed(ConnectionFailed):
    """TLS certificate verification failed while connecting."""


class RestrictedAccess(GitHubError):
    """An upstream HTTP 451 signals a legal restriction on access."""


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


def _timestamp(value: object) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str) or value[10:11] != "T":
        raise UnexpectedResponse()
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise UnexpectedResponse()
        return stamp.astimezone(UTC)
    except (TypeError, ValueError, OverflowError):
        raise UnexpectedResponse() from None


def _age_days(stamp: datetime | None, now: datetime) -> int | None:
    return (now - stamp).days if stamp and stamp <= now else None


def _feature_enabled(info: dict, field: str) -> bool:
    enabled = info.get(field, True)
    if not isinstance(enabled, bool):
        raise UnexpectedResponse()
    return enabled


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
    _timestamp(info.get("pushed_at"))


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
    if response.status_code == 451:
        raise RestrictedAccess()
    if response.is_server_error:
        raise GitHubUnavailable(_positive_seconds(response.headers.get("Retry-After")))
    if not response.is_success:
        raise UnexpectedResponse()
    return response


def _get(client: httpx.Client, path: str, **params) -> httpx.Response:
    """Classify transport failures before choosing full or partial recovery."""
    try:
        return client.get(path, params=params or None, follow_redirects=False)
    except (httpx.InvalidURL, httpx.DecodingError, UnicodeError):
        raise UnexpectedResponse() from None
    except httpx.RemoteProtocolError as error:
        # HTTPX builds next_request even with redirects disabled. It wraps
        # an invalid Location in the same exception as a dropped connection.
        if isinstance(error.__context__, httpx.InvalidURL):
            raise UnexpectedResponse() from None
        raise
    except (httpx.ConnectError, ssl.SSLCertVerificationError) as error:
        # HTTPX and its transport wrap the TLS exception. Never match prose.
        cause: BaseException | None = error
        seen = set()
        while cause is not None and cause not in seen:
            if isinstance(cause, ssl.SSLCertVerificationError):
                raise CertificateFailed() from None
            seen.add(cause)
            cause = cause.__cause__ or cause.__context__
        raise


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
        response = _get(client, path + suffix, **params)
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


def _page(response: httpx.Response, limit: int) -> list[dict]:
    data = _json(response)
    if not isinstance(data, list) or len(data) > limit or not all(isinstance(row, dict) for row in data):
        raise UnexpectedResponse()
    return data


def _open_prs(
    client: httpx.Client, path: str, aliases: tuple[str, ...], now: datetime,
) -> tuple[int | None, int | None]:
    """Get the least recently updated PR and count via the last page number."""
    response = _repository_get(
        client, path, "/pulls", aliases, state="open", sort="updated", direction="asc", per_page=1,
    )
    rows = _page(_checked(response, "Pull requests"), 1)
    count: int | None = len(rows)
    pagination = response.links
    if not rows and ("next" in pagination or "last" in pagination):
        raise UnexpectedResponse()
    if "last" in pagination:
        last = pagination["last"]["url"]
        match = re.search(r"[?&]page=([1-9][0-9]{0,14})(?:&|$)", last)
        if not match:
            raise UnexpectedResponse()
        count = int(match.group(1))
        if "next" in pagination and count < 2:
            raise UnexpectedResponse()
    elif "next" in pagination:
        # One row and a next page prove at least two PRs, not an exact total.
        count = None
    return count, _age_days(_timestamp(rows[0].get("updated_at")), now) if rows else None


def _date_range(dates: list[datetime]) -> tuple[str | None, str | None]:
    if not dates:
        return None, None
    return min(dates).isoformat(), max(dates).isoformat()


def _closed_prs(
    client: httpx.Client, path: str, aliases: tuple[str, ...], now: datetime,
) -> dict:
    response = _repository_get(
        client, path, "/pulls", aliases, state="closed", sort="updated",
        direction="desc", per_page=CLOSED_PR_LIMIT,
    )
    rows = _page(_checked(response, "Pull requests"), CLOSED_PR_LIMIT)
    durations = []
    user_durations = []
    user_prs = 0
    bot_prs = 0
    dates = []
    excluded = 0
    inverted = 0
    for row in rows:
        if "merged_at" not in row:
            raise UnexpectedResponse()
        merged = _timestamp(row["merged_at"])
        duration = None
        if merged is not None:
            created = _timestamp(row.get("created_at"))
            if created is None:
                raise UnexpectedResponse()
            if merged < created or merged > now:
                excluded += 1
                inverted += int(merged < created)
                continue
            dates.append(merged)
            duration = (merged - created).total_seconds()
            durations.append(duration)

        author = row.get("user")
        kind = author.get("type") if isinstance(author, dict) else None
        if kind == "User":
            user_prs += 1
            if duration is not None:
                user_durations.append(duration)
        elif kind == "Bot":
            bot_prs += 1
    first, last = _date_range(dates)
    sample_size = len(rows) - excluded
    return {
        "sample_size": sample_size,
        "partial": "next" in response.links or excluded > 0,
        "excluded": excluded,
        **({"inverted": inverted} if inverted else {}),
        "merged": len(durations),
        "closed_unmerged": sample_size - len(durations),
        "median_merge_seconds": median(durations) if durations else None,
        "author_breakdown": {
            "bot_prs": bot_prs,
            "user_prs": user_prs,
            "unknown_prs": sample_size - bot_prs - user_prs,
            "user_merged": len(user_durations),
            "user_median_merge_seconds": median(user_durations) if user_durations else None,
        },
        "first_merge_at": first,
        "last_merge_at": last,
    }


def _latest_release(
    client: httpx.Client, path: str, aliases: tuple[str, ...], now: datetime,
) -> dict | None:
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
    # Python accepts compact ISO times that JavaScript Date cannot parse.
    published = _timestamp(data.get("published_at"))
    return {
        "tag": data.get("tag_name"),
        "name": data.get("name"),
        "published_at": published.isoformat().replace("+00:00", "Z") if published else None,
        "age_days": _age_days(published, now),
    }


def _contributors(rows: list[dict]) -> dict:
    counts = Counter()
    bots = 0
    for row in rows:
        author = row.get("author")
        if not isinstance(author, dict):
            continue
        user_id = author.get("id")
        if author.get("type") == "Bot":
            bots += 1
        elif author.get("type") == "User" and type(user_id) is int and user_id > 0:
            counts[user_id] += 1
    return {
        "linked_authors": len(counts),
        "linked_commits": counts.total(),
        "top_author_commits": max(counts.values(), default=0),
        "bot_commits": bots,
        "unlinked_commits": len(rows) - counts.total() - bots,
    }


def _commits_last_window(
    client: httpx.Client, path: str, aliases: tuple[str, ...], now: datetime,
) -> dict:
    since = now - timedelta(days=ACTIVITY_WINDOW_DAYS)
    response = _repository_get(
        client, path, "/commits", aliases, since=since.isoformat(), until=now.isoformat(),
        per_page=COMMIT_LIMIT,
    )
    # GitHub returns a conflict for an empty repository.
    rows = [] if response.status_code == 409 else _page(_checked(response, "Contents"), COMMIT_LIMIT)
    daily = [0] * ACTIVITY_WINDOW_DAYS
    eligible = []
    undated = 0
    for row in rows:
        commit = row.get("commit")
        committer = commit.get("committer") if isinstance(commit, dict) else None
        stamp = _timestamp(committer.get("date") if isinstance(committer, dict) else None)
        if stamp is None:
            # Keep rows from the bounded query unless their dates contradict it.
            undated += 1
        elif since < stamp <= now:
            daily[-1 - (now - stamp).days] += 1
        else:
            continue
        eligible.append(row)
    excluded = len(rows) - len(eligible)
    complete = not (undated or excluded)
    return {
        "commits_last_30d": len(eligible),
        "commits_excluded": excluded,
        "commits_undated": undated,
        "commits_truncated": "next" in response.links,
        "daily_commits": daily if complete else None,
        "active_days": sum(count > 0 for count in daily) if complete else None,
        "contributors": _contributors(eligible),
    }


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


@contextmanager
def _service_guard(operation: str, canonical: str | None = None) -> Iterator[None]:
    remaining = cooldown.service_wait(operation, canonical=canonical)
    if remaining:
        # A local refusal must never restart the original wait.
        raise GitHubUnavailable(remaining)
    try:
        yield
    except GitHubUnavailable as error:
        if error.retry_after:
            error.retry_after = cooldown.service_wait(
                operation, canonical=canonical, retry_after=error.retry_after,
            )
        raise


def verify_token() -> None:
    """Check a personal token without returning or storing user data."""
    with _service_guard("verify"), _client() as client:
        response = _get(client, "/user")
        if response.status_code == 404:
            raise UnexpectedResponse()
        _checked(response, None)
        if response.status_code != 200:
            raise UnexpectedResponse()
        data = _json(response)
        user_id = data.get("id") if isinstance(data, dict) else None
        if type(user_id) is not int or user_id <= 0:
            raise UnexpectedResponse()


@contextmanager
def _public_repository(
    owner: str, repo: str, section: str | None = None, *, client: httpx.Client | None = None,
) -> Iterator[tuple[httpx.Client, dict, str, tuple[str, ...]]]:
    suffix = f"/{section}" if section else ""
    requested = f"{owner}/{repo}".lower() + suffix
    path = f"/repos/{owner}/{repo}"
    # Open one client after checking the requested name. Keep it for both
    # stages, but never let the first guard re-record the second guard's wait.
    with ExitStack() as stack:
        with _service_guard(requested):
            api = stack.enter_context(_client(client))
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
        aliases = (f"/repos/{info['full_name']}", f"/repositories/{info.get('id')}")
        # Only verified public metadata, never a redirect alone, can link waits.
        with _service_guard(requested, info["full_name"].lower() + suffix):
            yield api, info, metadata.request.url.path, aliases


def _issue_closure(
    api: httpx.Client, path: str, aliases: tuple[str, ...], enabled: bool, now: datetime,
) -> dict:
    rows = []
    durations = []
    dates = []
    week = timedelta(days=7)
    reasons = {"completed": 0, "not_planned": 0, "duplicate": 0, "unknown": 0}
    excluded_prs = 0
    skipped_dates = 0
    inverted = 0
    has_more = False
    if enabled:
        response = _repository_get(
            api, path, "/issues", aliases, state="closed", sort="updated",
            direction="desc", per_page=MAINTENANCE_LIMIT,
        )
        rows = _page(_checked(response, "Issues"), MAINTENANCE_LIMIT)
        has_more = "next" in response.links
        for row in rows:
            if "pull_request" in row:
                excluded_prs += 1
                continue
            created, closed = _timestamp(row.get("created_at")), _timestamp(row.get("closed_at"))
            reversed_dates = created is not None and closed is not None and closed < created
            if created is None or closed is None or closed > now or reversed_dates:
                skipped_dates += 1
                if reversed_dates:
                    inverted += 1
                continue
            dates.append(closed)
            duration = closed - created
            durations.append(duration.total_seconds())
            if duration <= week:
                reason = row.get("state_reason")
                if not isinstance(reason, str) or reason not in reasons:
                    reason = "unknown"
                reasons[reason] += 1
    first, last = _date_range(dates)
    return {
        "enabled": enabled,
        "items_scanned": len(rows),
        "excluded_prs": excluded_prs,
        **({"inverted": inverted} if inverted else {}),
        "sample_size": len(durations),
        "median_close_seconds": median(durations) if durations else None,
        "closed_within_7d": sum(reasons.values()),
        "closed_within_7d_reasons": reasons,
        "first_event_at": first,
        "last_event_at": last,
        "has_more": has_more,
        "skipped_dates": skipped_dates,
        "partial": has_more or skipped_dates > 0,
    }


def _release_frequency(
    api: httpx.Client, path: str, aliases: tuple[str, ...], now: datetime,
) -> dict:
    response = _repository_get(api, path, "/releases", aliases, per_page=MAINTENANCE_LIMIT)
    rows = _page(_checked(response, "Contents"), MAINTENANCE_LIMIT)
    has_more = "next" in response.links
    skipped_dates = 0
    cutoff = now - timedelta(days=365)
    dates = []
    for row in rows:
        # A token with push access can expose drafts. Require explicit stable flags.
        if row.get("draft") is True or row.get("prerelease") is True:
            continue
        if row.get("draft") is not False or row.get("prerelease") is not False:
            raise UnexpectedResponse()
        published = _timestamp(row.get("published_at"))
        if published is None or published > now:
            skipped_dates += 1
            continue
        dates.append(published)
    recent = sorted(date for date in dates if date >= cutoff)
    first, last = _date_range(recent)
    gaps = [(end - start).total_seconds() for start, end in pairwise(recent)]
    return {
        "sample_size": len(dates),
        "releases_last_year": len(recent),
        "release_days_last_year": len({stamp.date() for stamp in recent}),
        "median_interval_seconds": median(gaps) if gaps else None,
        "first_event_at": first,
        "last_event_at": last,
        "has_more": has_more,
        "skipped_dates": skipped_dates,
        "partial": has_more or skipped_dates > 0,
    }


def fetch_maintenance(owner: str, repo: str, section: str) -> dict:
    """Recheck visibility before each independently requested maintenance section."""
    with _public_repository(owner, repo, section) as (api, info, path, aliases):
        now = datetime.now(UTC)
        if section == "issues":
            enabled = _feature_enabled(info, "has_issues")
            metrics = _issue_closure(api, path, aliases, enabled, now)
        else:
            metrics = _release_frequency(api, path, aliases, now)
    return {"full_name": info["full_name"], "fetched_at": now.isoformat(), **metrics}


def _merge_sample(api: httpx.Client, path: str, aliases: tuple[str, ...], now: datetime) -> dict:
    """Degrade only this sample on transient failures. Keep access and quota errors blocking."""
    try:
        return _closed_prs(api, path, aliases, now)
    except GitHubUnavailable as error:
        result = {"error": "github_unavailable"}
        if error.retry_after:
            result["retry_after_seconds"] = error.retry_after
        return result
    except httpx.ConnectTimeout:
        return {"error": "github_timeout", "phase": "connect"}
    except httpx.TimeoutException:
        return {"error": "github_timeout"}
    except CertificateFailed:
        return {"error": "github_certificate"}
    except httpx.RequestError:
        return {"error": "github_connection"}


def fetch_summary(owner: str, repo: str, client: httpx.Client | None = None) -> dict:
    """Return the normalized summary defined in docs/specs/api.md."""
    with _public_repository(owner, repo, client=client) as (api, info, path, aliases):
        now = datetime.now(UTC)
        enabled = _feature_enabled(info, "has_pull_requests")
        issues_enabled = _feature_enabled(info, "has_issues")
        open_prs, inactivity = _open_prs(api, path, aliases, now) if enabled else (None, None)
        release = _latest_release(api, path, aliases, now)
        commits = _commits_last_window(api, path, aliases, now)
        pull_requests = _merge_sample(api, path, aliases, now) if enabled else {"enabled": False}
    # Separate requests can disagree if a PR opened between snapshots.
    total = info["open_issues_count"]
    open_issues = total - open_prs if issues_enabled and open_prs is not None and open_prs <= total else None
    license_info = info.get("license") or {}
    return {
        "fetched_at": now.isoformat(),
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
        "issues": {
            **({} if issues_enabled else {"enabled": False}),
            "open_issues": open_issues,
            "open_prs": open_prs,
            **({"open_prs_min": 2} if enabled and open_prs is None else {}),
            "longest_inactivity_days": inactivity,
        },
        "pull_requests": pull_requests,
        "release": release,
        "activity": {
            **commits,
            "last_push": info.get("pushed_at"),
        },
    }
