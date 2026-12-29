"""Run the real FastAPI app with a local GitHub double for browser checks."""

import argparse
import json
import ssl
import threading
import time
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from email.utils import formatdate
from functools import partial

import httpx
import pytest
import uvicorn

from app import cache, cooldown, github
from app.main import app


def _maintenance_response(name, section, request, first):
    now = datetime.now(UTC)

    def ago(days):
        return (now - timedelta(days=days)).isoformat()

    headers = {"Link": f'<{request.url}&page=2>; rel="next"'} if name == "busy" else {}
    if name == "details-throttled":
        return httpx.Response(429, headers={"Retry-After": "75"})
    if section == "issues":
        if first:
            if name == "details-no-reset":
                return httpx.Response(403, headers={"X-RateLimit-Remaining": "0"})
            if name == "details-primary":
                return httpx.Response(403, headers={"X-RateLimit-Remaining": "0", "Retry-After": "75"})
            if name == "details-limit":
                return httpx.Response(429, headers={"Retry-After": "75"})
            if name == "details-delay":
                return httpx.Response(502, headers={"Retry-After": "75"})
            failures = {"details-denied": 403, "details-token": 401,
                        "details-outage": 502, "details-missing": 404}
            if name in failures:
                return httpx.Response(failures[name], json={"message": "hidden-details"})
        outcomes = [(1, "completed"), (5, "not_planned"), (7, "duplicate"), (19, "completed")]
        rows = [
            {"created_at": ago(age + lifetime), "closed_at": ago(age), "state_reason": reason}
            for age, (lifetime, reason) in enumerate(outcomes, start=1)
        ]
        rows.append({"pull_request": {}, "created_at": ago(100), "closed_at": ago(5)})
        if name == "incomplete":
            rows = [{"created_at": ago(1), "closed_at": None}]
    else:
        if name == "details-release-limit" and first:
            return httpx.Response(429, headers={"Retry-After": "75"})
        if name == "details-release-delay" and first:
            return httpx.Response(503, headers={"Retry-After": "75"})
        if name == "details-contents" and first:
            return httpx.Response(403)
        rows = [
            {"draft": False, "prerelease": False, "published_at": ago(age)}
            for age in (12, 32, 72, 102, 412)
        ]
        rows.extend([
            {"draft": True, "prerelease": False, "published_at": ago(3), "name": "hidden-draft"},
            {"draft": False, "prerelease": True, "published_at": ago(8)},
        ])
        if name == "incomplete":
            rows = [{"draft": False, "prerelease": False, "published_at": None}]
        if name == "details-single":
            rows = rows[:1]
        if name == "details-clustered":
            day = (now - timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0)
            rows = [
                {"draft": False, "prerelease": False, "published_at": (day - timedelta(minutes=m)).isoformat()}
                for m in (0, 11, 22, 60 * 24 * 32)
            ]
            headers["Link"] = f'<{request.url}&page=2>; rel="next"'
    return httpx.Response(200, json=rows, headers=headers)


def _activity_response(tail, request, busy):
    now = datetime.now(UTC)

    def ago(days):
        return (now - timedelta(days=days, hours=1)).isoformat()

    if tail == ["releases", "latest"]:
        return httpx.Response(200, json={"tag_name": "v2.8.4", "published_at": ago(12)})
    if tail == ["pulls"]:
        if request.url.params["state"] == "open":
            return httpx.Response(200, json=[{"updated_at": ago(47)}],
                                  headers={"Link": f'<{request.url}&page=24>; rel="last"'})
        return httpx.Response(200, json=[
            {"created_at": ago(i + 2.5), "merged_at": ago(i) if i % 6 else None,
             "closed_at": ago(i),
             "user": {"type": "Bot" if i <= 10 else "User"} if i <= 48 else None}
            for i in range(1, 51)
        ], headers={"Link": f'<{request.url}&page=2>; rel="next"'} if busy else {})
    assert tail == ["commits"]
    counts = [2, 0, 3, 5, 0, 1, 4, 7, 1, 0, 0, 5, 3, 6, 0,
              4, 0, 2, 3, 0, 0, 6, 4, 8, 2, 3, 1, 0, 7, 3]
    authors = [{"type": "User", "id": i} for i in (1, 1, 1, 1, 2, 3, 4, 5)]
    authors.extend([{"type": "Bot", "id": 10}, None])
    commits = []
    for day, count in enumerate([10] * 10 if busy else reversed(counts)):
        for _ in range(count):
            author = authors[len(commits) % len(authors)]
            commits.append({"commit": {"committer": {"date": ago(day)}}, "author": author})
    headers = {"Link": f'<{request.url}&page=2>; rel="next"'} if busy else {}
    return httpx.Response(200, json=commits, headers=headers)


def _evidence_response(name, tail, request):
    """Edge cases where the first page alone could suggest a misleading total."""
    now = datetime.now(UTC)
    tomorrow = (now + timedelta(days=1)).isoformat()
    more = {"Link": f'<{request.url}&page=2>; rel="next"'}
    if tail == ["pulls"]:
        if request.url.params["state"] == "open":
            if name == "evidence-bots":
                return httpx.Response(200, json=[{"updated_at": (now - timedelta(days=3)).isoformat()}])
            headers = {}
            if name == "evidence-next":
                headers = more
            elif name == "evidence-conflict":
                headers = {"Link": f'<{request.url}&page=4>; rel="last"'}
            return httpx.Response(200, json=[{"updated_at": "2022-04-12T00:00:00Z"}], headers=headers)
        merged = {"created_at": "2022-04-10T00:00:00Z", "merged_at": "2022-04-11T00:00:00Z"}
        bot = {**merged, "user": {"type": "Bot"}}
        user = {**merged, "user": {"type": "User"}}
        unmerged = {**user, "merged_at": None}
        if name == "evidence-history":
            rows = []
            for day in ("2020-02-11", "2016-04-15", "2013-03-12"):
                rows.append({**user, "created_at": day + "T00:00:00Z", "merged_at": day + "T06:12:00Z"})
            return httpx.Response(200, json=rows + [unmerged] * 47, headers=more)
        if name == "evidence-minority":
            # Bot PRs are a minority of the sample but a majority of the merges.
            rows = []
            for i in range(50):
                is_bot = i < 11
                closed = now - timedelta(days=i + 1)
                wait = timedelta(days=1.8 if is_bot else 28.2)
                rows.append({"user": {"type": "Bot" if is_bot else "User"},
                             "created_at": (closed - wait).isoformat(),
                             "merged_at": closed.isoformat() if i < 7 or 11 <= i < 15 else None})
            return httpx.Response(200, json=rows, headers=more)
        if name == "evidence-bots":
            rows = []
            for i in range(50):
                closed = now - timedelta(days=i + 1)
                is_bot = i < 40
                wait = timedelta(minutes=10) if is_bot else timedelta(days=20)
                rows.append({"created_at": (closed - wait).isoformat(),
                             "merged_at": closed.isoformat() if i < 43 else None,
                             "user": {"type": "Bot" if is_bot else "User"}})
            return httpx.Response(200, json=rows)
        if name == "evidence-only-bots":
            return httpx.Response(200, json=[bot, bot])
        if name == "evidence-equal-medians":
            # All three merged in one day, but one has no author type.
            return httpx.Response(200, json=[user, user, merged])
        if name == "evidence-user-no-merges":
            return httpx.Response(200, json=[bot, unmerged])
        if name == "evidence-mixed-authors":
            return httpx.Response(200, json=[
                bot, {**user, "merged_at": user["created_at"]}, unmerged, {**merged, "user": None},
                {**user, "merged_at": tomorrow}, {**bot, "merged_at": "2022-04-09T00:00:00Z"},
            ])
        if name == "evidence-inverted":
            return httpx.Response(200, json=[merged, {**merged, "merged_at": "2022-04-09T00:00:00Z"}])
        if name == "evidence-small":
            return httpx.Response(200, json=[merged] + [{"merged_at": None}] * 49, headers=more)
        if name in ("evidence-future", "evidence-filtered"):
            future = {**merged, "merged_at": tomorrow}
            return httpx.Response(200, json=[future] if name == "evidence-filtered" else [merged, future])
    if tail == ["commits"] and name == "evidence-single-commit":
        commit = {"committer": {"date": (now - timedelta(days=1)).isoformat()}}
        return httpx.Response(200, json=[{"commit": commit, "author": {"type": "User", "id": 1}}])
    if tail == ["commits"] and name in ("evidence-future", "evidence-mixed"):
        assert "until" in request.url.params
        # Only the third author has commits in the bounded response with no known date conflict.
        commits = [(-1, 1)] if name == "evidence-future" else [(-1, 1), (31, 2), (1, 3), (None, 3)]
        rows = []
        for age, author in commits:
            date = (now - timedelta(days=age)).isoformat() if age is not None else None
            rows.append({"commit": {"committer": {"date": date}},
                         "author": {"type": "User", "id": author}})
        return httpx.Response(200, json=rows)
    if tail == ["issues"]:
        issue = {"created_at": "2022-04-11T00:00:00Z", "closed_at": "2022-04-12T00:00:00Z"}
        if name == "evidence-one-long":
            issue["created_at"] = "2016-06-18T00:00:00Z"
        if name == "evidence-small":
            issue["state_reason"] = "not_planned"
        if name == "evidence-few-issues":
            closed = datetime(2022, 4, 12, tzinfo=UTC)
            rows = [{"created_at": (closed - timedelta(days=duration)).isoformat(),
                     "closed_at": closed.isoformat()} for duration in (1, 794.8, 795, 1200)]
            return httpx.Response(200, json=rows + [{"pull_request": {}}] * 96, headers=more)
        if name in ("evidence-issue-mixed", "evidence-issue-all-inverted"):
            inverted = {**issue, "closed_at": "2022-04-10T00:00:00Z"}
            valid = [issue] * 99 if name == "evidence-issue-mixed" else []
            return httpx.Response(200, json=[inverted, *valid])
        if name == "evidence-filtered":
            return httpx.Response(200, json=[{**issue, "closed_at": tomorrow}])
        return httpx.Response(200, json=[{"pull_request": {}}] * 99 + [issue], headers=more)
    if tail == ["releases"]:
        if name == "evidence-history":
            return httpx.Response(200, json=[
                {"draft": False, "prerelease": False, "published_at": (now - timedelta(days=age)).isoformat()}
                for age in (93, 155.5, 410)
            ])
        if name == "evidence-filtered":
            return httpx.Response(200, json=[{"draft": False, "prerelease": False, "published_at": tomorrow}])
        return _maintenance_response("busy", "releases", request, True)
    if name in ("evidence-history", "evidence-archive-empty") and tail == ["releases", "latest"]:
        return httpx.Response(404)
    if name == "evidence-filtered" and tail == ["releases", "latest"]:
        return httpx.Response(200, json={"tag_name": "v2.8.4", "published_at": tomorrow})
    if name == "evidence-compact" and tail == ["releases", "latest"]:
        return httpx.Response(200, json={"tag_name": "v1", "published_at": "2022-04-01T120000Z"})
    return _activity_response(tail, request, False)


class FakeGitHub:
    """Repository names select scenarios. No production route selects a mock."""

    def __init__(self):
        self.calls = Counter()
        self.failures = {}
        self.verification = 200
        self.elapsed = 0.0
        self.late_delay = 30
        self.late_started = threading.Event()
        self.release_late = threading.Event()
        self.partial_started = threading.Event()
        self.release_partial = threading.Event()
        self.joined = None

    def __call__(self, request):
        path = request.url.path
        self.calls[path] += 1
        assert request.url.host == "api.github.com"
        failure = self.failures.get((path, self.calls[path]))
        if failure == "disconnect":
            raise httpx.RemoteProtocolError("hidden-disconnect", request=request)
        if failure == "certificate":
            raise httpx.ConnectError("hidden-tls") from ssl.SSLCertVerificationError("hidden-issuer")
        if failure == "restricted":
            return httpx.Response(451, text="hidden-restriction")
        if failure == "gzip":
            return httpx.Response(200, headers={"Content-Encoding": "gzip"}, content=b"hidden-broken")
        if failure == "idna":
            return httpx.Response(302, headers={"Location": "https://xn--/hidden-target"})
        if self.joined is not None:
            assert self.joined.wait(timeout=5), "Expected a second tab to join the lookup"
        if path == "/user":
            if self.verification == 503:
                return httpx.Response(503, headers={"Retry-After": "45"})
            return httpx.Response(self.verification, json={"id": 1, "login": "hidden-login"})

        if path == "/repos/octo/renamed":
            return httpx.Response(301, headers={"Location": "https://api.github.com/repositories/42"})
        if path == "/repos/octo/renamed-analytics":
            return httpx.Response(301, headers={"Location": "/repos/octo/analytics"})
        if path == "/repos/octo/old-partial":
            return httpx.Response(301, headers={"Location": "/repos/octo/evidence-outage"})
        if path == "/repos/octo/old-hard":
            return httpx.Response(301, headers={"Location": "/repos/octo/evidence-release-delay"})
        if path == "/repos/octo/old-issues" and self.calls[path] > 1:
            return httpx.Response(301, headers={"Location": "/repos/octo/details-delay"})
        if path == "/repos/octo/old-releases" and self.calls[path] > 1:
            return httpx.Response(301, headers={"Location": "/repos/octo/details-release-delay"})
        if path == "/repos/octo/details-moved" and self.calls[path] > 1:
            return httpx.Response(301, headers={"Location": "/repos/octo/analytics"})
        if path.startswith("/repositories/42"):
            path = path.replace("/repositories/42", "/repos/octo/hello", 1)
        if path == "/repos/octo/redirect-private":
            return httpx.Response(301, headers={"Location": "/repos/octo/private"})
        if path == "/repos/octo/redirect-loop":
            return httpx.Response(302, headers={"Location": path})
        if path == "/repos/octo/redirect-offsite":
            return httpx.Response(302, headers={"Location": "https://example.com/hidden-target"})
        if self.calls[path] == 1:
            if path == "/repos/octo/connect-timeout":
                raise httpx.ConnectTimeout("hidden-failure")
            if path == "/repos/octo/sso":
                return httpx.Response(403, headers={"X-GitHub-SSO": "required; url=https://example.com/hidden-sso"})
            if path == "/repos/octo/permission-hint":
                return httpx.Response(403, headers={"X-Accepted-GitHub-Permissions": "contents=read"})
        _, _, owner, name, *tail = path.split("/")
        if name == "token" or request.headers.get("authorization") == "Bearer mock-only-rejected":
            return httpx.Response(401)
        if name == "denied" and tail == ["pulls"]:
            return httpx.Response(403, json={"message": "hidden-denial"})
        if name == "missing":
            return httpx.Response(404)
        if name == "offline":
            raise httpx.ConnectError("hidden-failure")
        if name == "timeout" and not tail and self.calls[path] == 1:
            raise httpx.ReadTimeout("hidden-failure")
        if name == "malformed":
            return httpx.Response(200, text="<html>hidden-response</html>")
        if name == "badstatus":
            return httpx.Response(422)
        if name == "outage" or (name == "outage-once" and not tail and self.calls[path] == 1):
            return httpx.Response(503, headers={"Retry-After": "45"})
        if name == "unavailable":
            return httpx.Response(502)
        if name in ("primary", "no-reset", "combined") or (
            name == "quota" and "authorization" not in request.headers
        ):
            headers = {"X-RateLimit-Remaining": "0"}
            if name != "no-reset":
                headers["X-RateLimit-Reset"] = str(int(time.time()) + 120)
            if name == "combined":
                headers["Retry-After"] = "75"
                return httpx.Response(403, headers=headers, json={"message": "Secondary rate limit"})
            return httpx.Response(403, headers=headers)
        if name in ("combined-long", "combined-fallback"):
            headers = {}
            if self.calls[path] == 1:
                now = int(time.time())
                headers = {
                    "Date": formatdate(now, usegmt=True),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(now + (600 if name == "combined-long" else 15)),
                }
            if name == "combined-long":
                headers["Retry-After"] = "75"
            return httpx.Response(403, headers=headers, json={"message": "Secondary rate limit"})
        if name == "clock-skew":
            now = int(time.time()) + 3600
            return httpx.Response(403, headers={
                "Date": formatdate(now, usegmt=True),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(now + 600),
            })
        if name in ("past-reset", "bad-reset", "delay-only"):
            headers = {"X-RateLimit-Remaining": "0"}
            if name == "delay-only":
                headers["Retry-After"] = "7"
            elif name == "past-reset":
                headers["X-RateLimit-Reset"] = str(int(time.time()) - 30)
            else:
                headers["X-RateLimit-Reset"] = "not-a-timestamp"
            return httpx.Response(403, headers=headers)
        if name == "long-primary":
            return httpx.Response(403, headers={"X-RateLimit-Remaining": "0", "Retry-After": "100"})
        if name in ("late-limit", "late-primary"):
            self.late_started.set()
            assert self.release_late.wait(timeout=10), "Expected second lookup to finish"
            if name == "late-primary":
                return httpx.Response(403, headers={"X-RateLimit-Remaining": "0", "Retry-After": "100"})
            return httpx.Response(429, headers={"Retry-After": str(self.late_delay)})
        if name == "short-limit":
            return httpx.Response(429, headers={"Retry-After": "3"})
        if name == "fallback":
            return httpx.Response(429)
        if name == "secondary" or (name == "retry" and not tail and self.calls[path] == 1):
            return httpx.Response(429, headers={"Retry-After": "75"})

        if tail == ["pulls"] and request.url.params["state"] == "closed" and self.calls[path] == 2:
            if name == "evidence-disconnect":
                raise httpx.RemoteProtocolError("hidden-transport-detail", request=request)
            if name == "evidence-bad-redirect":
                return httpx.Response(301, headers={"Location": "https://api.github.com:hidden/repos/octo/hello/pulls"})
            if name == "evidence-late-outage":
                self.partial_started.set()
                assert self.release_partial.wait(timeout=10), "Expected quota response first"
            if name in ("evidence-outage", "evidence-late-outage", "evidence-archive-outage"):
                return httpx.Response(502, headers={"Retry-After": "35"})
            if name == "evidence-connect":
                raise httpx.ConnectTimeout("hidden-connection")
            if name == "evidence-read":
                raise httpx.ReadTimeout("hidden-timeout")
        if path == "/repos/octo/evidence-release-delay/releases/latest" and self.calls[path] == 1:
            return httpx.Response(503, headers={"Retry-After": "35"})
        if path == "/repos/octo/evidence-archive-limit/issues" and self.calls[path] == 1:
            self.late_started.set()
            assert self.release_late.wait(timeout=10), "Expected the archive history toggle to be usable"
            return httpx.Response(429, headers={"Retry-After": "75"})
        if name.startswith("evidence-") and tail:
            return _evidence_response(name, tail, request)
        if tail in (["issues"], ["releases"]) and (
            name in ("analytics", "busy", "incomplete") or name.startswith("details-")
        ):
            if name in ("details-late", "details-late-limit") and tail == ["issues"]:
                self.late_started.set()
                assert self.release_late.wait(timeout=10), "Expected new lookup before issue results"
                if name == "details-late-limit":
                    return httpx.Response(429, headers={"Retry-After": "30"})
            return _maintenance_response(name, tail[0], request, self.calls[path] == 1)
        if tail == ["releases", "latest"] and name.startswith("details-"):
            return _activity_response(tail, request, False)
        # A delayed detail leaves a populated, scrollable dashboard underneath.
        if name in ("analytics", "busy", "details-late") and tail:
            return _activity_response(tail, request, name == "busy")
        if name == "incomplete":
            if tail == ["commits"]:
                return httpx.Response(200, json=[{"author": None}])
            if tail == ["pulls"] and request.url.params["state"] == "closed":
                return httpx.Response(200, json=[{"merged_at": None}])
        if (name == "merge-limit" and tail == ["pulls"]
                and request.url.params["state"] == "closed" and self.calls[path] == 2):
            return httpx.Response(429, headers={"Retry-After": "75"})
        if tail == ["releases", "latest"]:
            return httpx.Response(404)
        if tail:
            return httpx.Response(200, json=[])
        private = name == "private"
        metadata = {
            "full_name": f"{owner}/{name}",
            "private": private,
            "visibility": "private" if private else "public",
            "html_url": f"https://github.com/{owner}/{name}",
            "description": "A sample public repository.",
            "stargazers_count": 12,
            "forks_count": 2,
            "subscribers_count": 1,
            "open_issues_count": 0 if name == "disabled" else 3,
            "has_issues": name not in ("disabled", "evidence-issues-disabled"),
            "has_pull_requests": name != "evidence-disabled",
        }
        if name == "tracker-turned-off" and self.calls[path] > 1:
            metadata["has_issues"] = False
        if name == "evidence-single-commit":
            metadata["license"] = {"spdx_id": "NOASSERTION"}
        if name in ("evidence-future", "evidence-archived"):
            metadata["pushed_at"] = (datetime.now(UTC) + timedelta(days=1)).isoformat()
            metadata["archived"] = name == "evidence-archived"
        elif name in ("evidence-archive-empty", "evidence-archive-outage", "evidence-archive-limit"):
            metadata["archived"] = True
        elif name.startswith("evidence-"):
            metadata["pushed_at"] = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
        if name in ("analytics", "busy", "details-late"):
            metadata.update(
                description="A toolkit for exploring and visualizing public datasets.",
                stargazers_count=12458, forks_count=1582, subscribers_count=280,
                open_issues_count=166, license={"spdx_id": "MIT"},
                pushed_at=(datetime.now(UTC) - timedelta(hours=2)).isoformat(),
            )
        if self.calls[path] == 1:
            if name == "null-stars":
                metadata["stargazers_count"] = None
            elif name == "null-issues":
                metadata["open_issues_count"] = None
            elif name == "invalid-date":
                metadata["pushed_at"] = "hidden-date"
            elif name == "invalid-link":
                metadata["html_url"] = "https://example.com/hidden-link"
            elif name == "mismatched-link":
                metadata["html_url"] = "https://github.com/octo/different"
            elif name == "bad-text":
                return httpx.Response(200, text=json.dumps({**metadata, "description": "\ud800"}))
            elif name == "bad-integer":
                return httpx.Response(200, text='{"count":' + "9" * 5000 + "}")
        return httpx.Response(200, json=metadata)


@contextmanager
def mock_github(mode="anonymous", *, freeze_time=False):
    fake = FakeGitHub()
    fake.verification = {"invalid": 401, "denied": 403}.get(mode, 200)
    with pytest.MonkeyPatch.context() as patch:
        patch.delenv("GITHUB_TOKEN", raising=False)
        if mode == "invalid":
            patch.setenv("GITHUB_TOKEN", "mock-only-rejected")
        elif mode != "anonymous":
            patch.setenv("GITHUB_TOKEN", "invalid…paste" if mode == "malformed" else "mock-only")
        client = partial(github.make_client, transport=httpx.MockTransport(fake))
        patch.setattr(github, "make_client", client)
        cache.clear()
        cooldown.clear()
        if freeze_time:
            patch.setattr(cooldown, "now", lambda: fake.elapsed)
        yield fake


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="anonymous",
                        choices=("anonymous", "valid", "invalid", "malformed", "denied"))
    parser.add_argument("--port", type=int, default=18490)
    args = parser.parse_args()
    with mock_github(args.mode):
        uvicorn.run(app, host="127.0.0.1", port=args.port)
