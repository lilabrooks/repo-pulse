"""Exercise local token handling and one-shot verification with no external calls."""

from functools import partial

import httpx
import pytest
from fastapi.testclient import TestClient

from app import github
from app.main import app

client = TestClient(app)
VERIFY = "/api/auth/verify"
HEADERS = {"X-Repo-Pulse": "verify"}
TOKEN = "mock-token-never-display"


@pytest.fixture
def upstream(monkeypatch):
    calls = []
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)

    def respond(request):
        calls.append(request)
        return httpx.Response(200, json={"id": 1, "login": "private-login"})

    monkeypatch.setattr(
        github,
        "make_client",
        partial(github.make_client, transport=httpx.MockTransport(respond)),
    )
    return calls


def test_status_is_local_and_verification_sends_only_server_token(upstream):
    status = client.get("/api/auth/status")
    assert status.status_code == 200 and status.json() == {"status": "configured"}
    assert status.headers["cache-control"] == "no-store"
    assert upstream == []

    verified = client.post(VERIFY, headers=HEADERS)
    assert verified.status_code == 200 and verified.json() == {"status": "verified"}
    assert verified.headers["cache-control"] == "no-store"
    (request,) = upstream
    assert request.method == "GET" and request.url == "https://api.github.com/user"
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert client.get("/api/auth/status").json() == {"status": "configured"}


def test_openapi_verification_example_works_without_client_credentials(upstream):
    doc = client.get("/openapi.json").json()
    assert doc["info"]["version"] == "3.0.0"
    operation = doc["paths"][VERIFY]["post"]
    assert "requestBody" not in operation and not operation.get("security")
    (header,) = operation["parameters"]
    assert header["in"] == "header" and header["required"] is True
    assert header["schema"]["enum"] == [header["example"]] == ["verify"]
    headers = {header["name"]: header["example"]}
    assert headers == HEADERS
    responses = operation["responses"]
    assert set(responses) == {"200", "400", "403", "502", "503", "504"}
    success = responses["200"]["content"]["application/json"]["schema"]
    assert set(success["properties"]["status"]["enum"]) == {"verified", "anonymous"}

    rejected = client.post(VERIFY)
    assert rejected.status_code == 400 and upstream == []
    error = responses["400"]["content"]["application/json"]["schema"]
    assert error["properties"]["code"]["enum"] == [rejected.json()["code"]]
    verified = client.post(VERIFY, headers=headers)
    assert verified.status_code == 200 and verified.json() == {"status": "verified"}
    assert len(upstream) == 1


def test_openapi_lookup_errors_distinguish_tokens_limits_and_missing_repositories():
    paths = client.get("/openapi.json").json()["paths"]
    for path in ["/api/repo/{owner}/{repo}", "/api/maintenance/{owner}/{repo}/{section}"]:
        responses = paths[path]["get"]["responses"]
        assert {"200", "400", "403", "404", "502", "503", "504"} <= responses.keys()
        assert "422" not in responses
        missing = responses["404"]["content"]["application/json"]["schema"]
        assert set(missing["properties"]) == {"detail"}
        gateway = responses["502"]["content"]["application/json"]["schema"]
        assert "invalid_token" in gateway["properties"]["code"]["enum"]
        limits = responses["503"]["content"]["application/json"]["schema"]
        assert set(limits["properties"]["code"]["enum"]) == {
            "primary_rate_limit", "secondary_rate_limit",
        }
        assert "stop" in limits["properties"]
        assert "Retry-After" in responses["503"]["headers"]


def test_anonymous_state_does_not_spend_quota(monkeypatch, upstream):
    monkeypatch.delenv("GITHUB_TOKEN")
    for response in [
        client.get("/api/auth/status"),
        client.post(VERIFY, headers=HEADERS),
    ]:
        assert response.status_code == 200 and response.json() == {
            "status": "anonymous"
        }
        assert response.headers["cache-control"] == "no-store"
    assert upstream == []


@pytest.mark.parametrize(
    "token",
    ["pasted…token", " leading", "trailing ", "a b", "a\nvalue", "\t", "a\x7fb"],
)
def test_malformed_token_never_reaches_github(monkeypatch, upstream, token):
    monkeypatch.setenv("GITHUB_TOKEN", token)
    for response in [
        client.get("/api/repo/octo/example"),
        client.post(VERIFY, headers=HEADERS),
    ]:
        assert response.status_code == 502
        assert response.json()["code"] == "invalid_token"
        assert response.json()["malformed"] is True
        assert "invalid characters" in response.json()["detail"]
        assert "Replace or remove" in response.json()["detail"]
        assert token not in response.text
    assert upstream == []


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"headers": {"X-Repo-Pulse": "wrong"}},
        {"headers": HEADERS, "json": {"token": "from-browser"}},
        {"headers": HEADERS, "params": {"token": "from-browser"}},
        {"headers": {**HEADERS, "Authorization": "Bearer from-browser"}},
    ],
)
def test_verify_rejects_invalid_requests_without_github_calls(upstream, options):
    response = client.post(VERIFY, **options)
    assert (
        response.status_code == 400
        and response.json()["code"] == "invalid_verification_request"
    )
    assert response.headers["cache-control"] == "no-store"
    assert "from-browser" not in response.text
    assert upstream == []


@pytest.mark.parametrize(
    "status, payload, expected_status, code",
    [
        (200, {}, 502, "github_response"),
        (200, {"id": True}, 502, "github_response"),
        (200, {"id": 0}, 502, "github_response"),
        (200, {"id": "123"}, 502, "github_response"),
        (201, {"id": 1}, 502, "github_response"),
        (401, {}, 502, "invalid_token"),
        (403, {}, 403, "access_denied"),
        (404, {}, 502, "github_response"),
        (429, {}, 503, "secondary_rate_limit"),
        (503, {}, 502, "github_unavailable"),
    ],
)
def test_verification_failures_keep_identity_private(
    monkeypatch, status, payload, expected_status, code
):
    def respond(request):
        return httpx.Response(status, json={**payload, "login": "private-login"})

    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(
        github,
        "make_client",
        partial(github.make_client, transport=httpx.MockTransport(respond)),
    )
    response = client.post(VERIFY, headers=HEADERS)
    assert response.status_code == expected_status
    assert response.json()["code"] == code
    if status == 401:
        assert response.json()["malformed"] is False
    assert response.headers["cache-control"] == "no-store"
    assert "private-login" not in response.text and TOKEN not in response.text
    assert "repository" not in response.json()["detail"]
