"""GitHub diagnostics, redirects and privacy under a mocked HTTP transport."""

import httpx
import pytest

from tests.test_repo_api import (
    REPO_INFO,
    TEST_TOKEN,
    client,
    fake_github,
    use_fake_github,
)


def test_connection_timeout_keeps_504_and_distinguishes_the_phase(monkeypatch):
    def timeout(request):
        raise httpx.ConnectTimeout("hidden-timeout", request=request)

    use_fake_github(monkeypatch, timeout, authenticated=True)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 504
    body = response.json()
    assert body["code"] == "github_timeout" and body["phase"] == "connect"
    assert body["detail"] == (
        "Connecting to api.github.com timed out. Check your network, VPN or "
        "firewall and GitHub Status, then try again."
    )
    assert "hidden-timeout" not in response.text and TEST_TOKEN not in response.text


@pytest.mark.parametrize(
    "hint, expected",
    [
        ("contents=read", "Contents"),
        ("issues=read", "Issues"),
        ("pull_requests=read", "Pull requests"),
        ("contents=read; issues=read", "Metadata"),
        ("administration=write", "Metadata"),
        ("hidden-value", "Metadata"),
    ],
)
def test_only_recognized_read_permissions_become_hints(monkeypatch, hint, expected):
    def denied(request):
        return httpx.Response(403, headers={"X-Accepted-GitHub-Permissions": hint})

    use_fake_github(monkeypatch, denied, authenticated=True)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 403 and response.json()["permission"] == expected
    assert "temporarily" in response.json()["detail"]
    assert hint not in response.text and TEST_TOKEN not in response.text


@pytest.mark.parametrize(
    "status, headers, code",
    [
        (403, {}, "access_denied"),
        (403, {"Retry-After": "60"}, "secondary_rate_limit"),
        (404, {}, None),
    ],
)
def test_sso_keeps_throttling_and_private_repository_precedence(monkeypatch, status, headers, code):
    def denied(request):
        return httpx.Response(status, headers={
            "X-GitHub-SSO": "required; url=https://example.com/hidden-url", **headers,
        })

    use_fake_github(monkeypatch, denied, authenticated=True)
    response = client.get("/api/repo/octo/hello")
    body = response.json()
    assert body.get("code") == code
    if code == "access_denied":
        assert body["sso_required"] and "SSO" in body["detail"]
    else:
        assert "sso_required" not in body
    if status == 404:
        assert body == {"detail": "repository not found"}
    assert "hidden-url" not in response.text and TEST_TOKEN not in response.text


@pytest.mark.parametrize("location", [
    "https://other.example/repos/octo/new",
    "http://api.github.com/repos/octo/new",
    "https://api.github.com:444/repos/octo/new",
    "https://api.github.com@other.example/repos/octo/new",
    "//other.example/repos/octo/new",
    "/user",
    "/repos/octo/..",
    "/repos/octo/hello",
    "/repos/octo/new/commits",
    "/repositories/123/contents",
    "",
])
def test_unsafe_or_looping_redirect_never_sends_a_second_request(monkeypatch, location):
    calls = []

    def moved(request):
        calls.append(request.url)
        return httpx.Response(301, headers={"location": location})

    use_fake_github(monkeypatch, moved, authenticated=True)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 502 and response.json()["code"] == "github_response"
    assert calls == ["https://api.github.com/repos/octo/hello"]
    assert TEST_TOKEN not in response.text and "other.example" not in response.text


def test_redirect_hop_limit(monkeypatch):
    calls = []

    def moved(request):
        calls.append(request.url)
        return httpx.Response(302, headers={"location": f"/repositories/{len(calls)}"})

    use_fake_github(monkeypatch, moved, authenticated=True)
    response = client.get("/api/repo/octo/old")
    assert response.status_code == 502 and response.json()["code"] == "github_response"
    assert len(calls) == 4


def test_private_destination_stops_before_any_related_requests(monkeypatch):
    calls = []

    def moved(request):
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(301, headers={"location": "https://api.github.com/repositories/42"})
        return httpx.Response(200, json={**REPO_INFO, "private": True, "visibility": "private"})

    use_fake_github(monkeypatch, moved, authenticated=True)
    response = client.get("/api/repo/octo/old")
    assert response.status_code == 404 and response.json() == {"detail": "repository not found"}
    assert calls == ["/repos/octo/old", "/repositories/42"]


@pytest.mark.parametrize("target, allowed", [
    ("/repositories/42/pulls?per_page=99", True),
    ("/repositories/43/pulls", False),
    ("/repositories/42/commits", False),
])
def test_redirects_stay_on_verified_repository_and_keep_original_filters(monkeypatch, target, allowed):
    calls = []

    def moved(request):
        calls.append(request.url.path)
        assert request.url.host == "api.github.com"
        if request.url.path == "/repos/octo/old":
            return httpx.Response(301, headers={"location": "/repos/octo/hello"})
        if request.url.path == "/repos/octo/hello":
            return httpx.Response(200, json={**REPO_INFO, "id": 42})
        if request.url.path == "/repos/octo/hello/pulls":
            return httpx.Response(307, headers={"location": target})
        if request.url.path == "/repositories/42/pulls":
            expected = (
                {"per_page": "1", "state": "open", "sort": "updated", "direction": "asc"}
                if calls.count("/repositories/42/pulls") == 1 else
                {"per_page": "50", "state": "closed", "sort": "updated", "direction": "desc"}
            )
            assert dict(request.url.params) == expected
            return httpx.Response(200, json=[])
        return fake_github(request)

    use_fake_github(monkeypatch, moved, authenticated=True)
    response = client.get("/api/repo/octo/old")
    if allowed:
        assert response.status_code == 200
        assert response.json()["repo"]["full_name"] == "octo/hello"
        assert calls.count("/repositories/42/pulls") == 2
    else:
        assert response.status_code == 502 and len(calls) == 3


def test_redirect_respects_concurrent_rate_limit(monkeypatch):
    from app import cooldown

    calls = []

    def moved(request):
        calls.append(request.url.path)
        cooldown.record(True, 60)
        return httpx.Response(301, headers={"location": "/repos/octo/hello"})

    use_fake_github(monkeypatch, moved, authenticated=True)
    response = client.get("/api/repo/octo/old")
    assert response.status_code == 503
    assert response.json()["code"] == "secondary_rate_limit"
    assert calls == ["/repos/octo/old"]
