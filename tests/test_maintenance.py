"""Offline checks for optional issue and release details (ADR 0013)."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from tests.test_repo_api import REPO_INFO, TEST_TOKEN, client, fake_github, use_fake_github

API = "/api/maintenance/octo/hello"
REPO = "/repos/octo/hello"
DAY = 86400
NOW = datetime.now(UTC)


def ago(days):
    return (NOW - timedelta(days=days)).isoformat()


def release(days):
    return {"draft": False, "prerelease": False, "published_at": ago(days)}


def test_closed_issue_sample_filters_prs_and_includes_exact_week(monkeypatch):
    def upstream(request):
        if request.url.path == REPO + "/issues":
            assert dict(request.url.params) == {
                "state": "closed", "sort": "updated", "direction": "desc", "per_page": "100",
            }
            return httpx.Response(200, json=[
                {"created_at": ago(10), "closed_at": ago(3)},
                {"created_at": ago(12), "closed_at": ago(3)},
                {"pull_request": {"url": "hidden"}, "created_at": ago(4), "closed_at": ago(4)},
            ])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    assert client.get(API + "/issues").json() == {
        "full_name": "octo/hello", "enabled": True, "partial": False,
        "sample_size": 2, "closed_within_7d": 1, "median_close_seconds": 8 * DAY,
    }


def test_release_sample_excludes_drafts_and_prereleases_and_sorts_by_publication(monkeypatch):
    def upstream(request):
        if request.url.path == REPO + "/releases":
            assert dict(request.url.params) == {"per_page": "100"}
            return httpx.Response(200, json=[
                release(370), release(11), release(15), release(1),
                {**release(2), "draft": True, "name": "secret"},
                {**release(5), "prerelease": True},
            ])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream, authenticated=True)
    assert client.get(API + "/releases").json() == {
        "full_name": "octo/hello", "partial": False, "sample_size": 4,
        "releases_last_year": 3, "median_interval_seconds": 7 * DAY,
    }


def test_disabled_issues_skip_list_and_cache_separately_from_summary_and_releases(monkeypatch):
    calls = []

    def upstream(request):
        path = request.url.path.lower()
        calls.append(path)
        if path == REPO:
            return httpx.Response(200, json={**REPO_INFO, "has_issues": False})
        if path == REPO + "/releases":
            return httpx.Response(200, json=[release(2)])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    assert client.get("/api/repo/octo/hello").status_code == 200
    calls.clear()
    issue = client.get(API + "/issues").json()
    assert issue["enabled"] is False and issue["median_close_seconds"] is None
    assert calls == [REPO]
    releases = client.get(API + "/releases").json()
    assert releases["releases_last_year"] == 1 and releases["median_interval_seconds"] is None
    for section, data in (("issues", issue), ("releases", releases)):
        assert client.get("/api/maintenance/OCTO/Hello/" + section).json() == data
    assert calls == [REPO, REPO, REPO + "/releases"]


@pytest.mark.parametrize("section, row", [
    ("issues", {"created_at": ago(2), "closed_at": None}),
    ("issues", {"created_at": ago(2), "closed_at": ago(-1)}),
    ("releases", {**release(1), "published_at": None}),
    ("releases", release(-1)),
])
def test_missing_or_future_dates_are_partial_not_a_complete_empty_sample(monkeypatch, section, row):
    def upstream(request):
        if request.url.path == REPO:
            return fake_github(request)
        return httpx.Response(200, json=[row])

    use_fake_github(monkeypatch, upstream)
    data = client.get(API + "/" + section).json()
    assert data["partial"] is True and data["sample_size"] == 0


@pytest.mark.parametrize("section, path, params", [
    ("issues", "/issues", {"state": "closed", "sort": "updated", "direction": "desc", "per_page": "100"}),
    ("releases", "/releases", {"per_page": "100"}),
    ("pull_requests", "/pulls", {"state": "closed", "sort": "updated", "direction": "desc", "per_page": "50"}),
])
def test_partial_pages_preserve_filters_on_safe_redirects(monkeypatch, section, path, params):
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        if request.url.path == REPO:
            return httpx.Response(200, json={**REPO_INFO, "id": 42})
        if request.url.path == REPO + path and request.url.params.get("state") != "open":
            return httpx.Response(301, headers={"Location": f"/repositories/42{path}?per_page=2"})
        if request.url.path == "/repositories/42" + path:
            assert dict(request.url.params) == params
            return httpx.Response(200, json=[], headers={"Link": '<https://example.org/>; rel="next"'})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    if section == "pull_requests":
        data = client.get("/api/repo/octo/hello").json()["pull_requests"]
        assert len(calls) == 6
    else:
        data = client.get(API + "/" + section).json()
        assert len(calls) == 3
    assert data["partial"] is True


@pytest.mark.parametrize("section, invalid", [
    ("issues", [{"created_at": ago(3), "closed_at": ago(4)}]),
    ("issues", [{"created_at": "unusable", "closed_at": ago(3)}]),
    ("releases", [{**release(2), "draft": 0}]),
    ("releases", [{"published_at": ago(2)}]),
    ("releases", [release(4)] * 101),
])
def test_malformed_details_do_not_poison_cache(monkeypatch, section, invalid):
    def upstream(request):
        if request.url.path == REPO:
            return fake_github(request)
        return httpx.Response(200, json=invalid)

    use_fake_github(monkeypatch, upstream)
    response = client.get(API + "/" + section)
    assert response.status_code == 502 and response.json()["code"] == "github_response"
    invalid.clear()
    data = client.get(API + "/" + section).json()
    assert data["sample_size"] == 0 and data["partial"] is False


@pytest.mark.parametrize("section", ["issues", "releases"])
def test_cached_summary_cannot_authorize_fresh_private_data(monkeypatch, section):
    private = False

    def upstream(request):
        if private:
            assert request.url.path == REPO
            return httpx.Response(200, json={**REPO_INFO, "visibility": "private", "private": True})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream, authenticated=True)
    assert client.get("/api/repo/octo/hello").status_code == 200
    private = True
    response = client.get(API + "/" + section)
    assert response.status_code == 404 and response.json() == {"detail": "repository not found"}


@pytest.mark.parametrize("section, permission", [("issues", "Issues"), ("releases", "Contents")])
def test_section_specific_read_permission(monkeypatch, section, permission):
    def upstream(request):
        if request.url.path == REPO:
            return fake_github(request)
        return httpx.Response(403, json={"message": "hidden-response"})

    use_fake_github(monkeypatch, upstream, authenticated=True)
    response = client.get(API + "/" + section)
    assert response.status_code == 403 and response.json()["permission"] == permission
    assert "hidden-response" not in response.text and TEST_TOKEN not in response.text


def test_section_throttle_blocks_fresh_lookups_but_preserves_cached_data(monkeypatch):
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        if request.url.path == REPO + "/issues":
            return httpx.Response(429, headers={"Retry-After": "120"})
        if request.url.path == REPO + "/releases":
            return httpx.Response(200, json=[release(1)])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    cached = client.get(API + "/releases").json()
    for path in (API + "/issues", "/api/repo/octo/hello"):
        response = client.get(path)
        assert response.status_code == 503 and response.json()["code"] == "secondary_rate_limit"
    assert client.get(API + "/releases").json() == cached
    assert calls == [REPO, REPO + "/releases", REPO, REPO + "/issues"]


@pytest.mark.parametrize("path", ["octo/bad%20name/issues", "octo/hello/commits", "octo/hello/extra/issues"])
def test_invalid_maintenance_inputs_stay_local(monkeypatch, path):
    use_fake_github(monkeypatch, lambda request: pytest.fail("unexpected GitHub request"))
    response = client.get("/api/maintenance/" + path)
    assert response.status_code == 400
