"""Run the real FastAPI app with a local GitHub double for browser checks."""

import argparse
import json
import threading
import time
from collections import Counter
from contextlib import contextmanager
from email.utils import formatdate
from functools import partial

import httpx
import pytest
import uvicorn

from app import cache, cooldown, github
from app.main import app


class FakeGitHub:
    """Repository names select scenarios. No production route selects a mock."""

    def __init__(self):
        self.calls = Counter()
        self.verification = 200
        self.elapsed = 0.0
        self.late_delay = 30
        self.late_started = threading.Event()
        self.release_late = threading.Event()

    def __call__(self, request):
        path = request.url.path
        self.calls[path] += 1
        assert request.url.host == "api.github.com"
        if path == "/user":
            return httpx.Response(self.verification, json={"id": 1, "login": "hidden-login"})

        if path == "/repos/octo/renamed":
            return httpx.Response(301, headers={"Location": "https://api.github.com/repositories/42"})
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
        if name == "outage":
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
        if name == "late-limit":
            self.late_started.set()
            assert self.release_late.wait(timeout=10), "Expected second lookup to finish"
            return httpx.Response(429, headers={"Retry-After": str(self.late_delay)})
        if name == "short-limit":
            return httpx.Response(429, headers={"Retry-After": "3"})
        if name == "fallback":
            return httpx.Response(429)
        if name == "secondary" or (name == "retry" and not tail and self.calls[path] == 1):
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
            "open_issues_count": 3,
        }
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
