"""Offline checks for optional issue and release details (ADR 0013)."""

from datetime import UTC, datetime, timedelta, timezone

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
                {"created_at": ago(10), "closed_at": ago(3), "state_reason": "completed"},
                {"created_at": ago(12), "closed_at": ago(3), "state_reason": "duplicate"},
                {"pull_request": {"url": "hidden"}, "created_at": ago(4), "closed_at": ago(4)},
            ])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get(API + "/issues").json()
    assert datetime.fromisoformat(data.pop("fetched_at")).tzinfo == UTC
    assert data == {
        "full_name": "octo/hello", "enabled": True, "partial": False,
        "sample_size": 2, "closed_within_7d": 1, "median_close_seconds": 8 * DAY,
        "closed_within_7d_reasons": {"completed": 1, "not_planned": 0, "duplicate": 0, "unknown": 0},
        "items_scanned": 3, "excluded_prs": 1, "skipped_dates": 0, "has_more": False,
        "first_event_at": ago(3), "last_event_at": ago(3),
    }


def test_only_eligible_quick_closures_contribute_reasons(monkeypatch):
    calls = []
    quick = {"created_at": ago(8), "closed_at": ago(1)}
    late = (NOW - timedelta(days=8, microseconds=1)).isoformat()

    def upstream(request):
        calls.append(request.url.path)
        if request.url.path == REPO + "/issues":
            rows = [{**quick, "state_reason": reason} for reason in (
                "completed", "not_planned", "duplicate", "duplicate", None, "unrecognized", {}, [],
            )]
            rows.extend([
                quick,
                {**quick, "created_at": late, "state_reason": "completed"},
                {**quick, "pull_request": {}, "state_reason": "completed"},
                {**quick, "closed_at": None, "state_reason": "completed"},
                {**quick, "closed_at": ago(-1), "state_reason": "completed"},
                {**quick, "closed_at": ago(9), "state_reason": "completed"},
            ])
            return httpx.Response(200, json=rows)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get(API + "/issues").json()
    assert data["sample_size"] == 10 and data["median_close_seconds"] == 7 * DAY
    assert data["skipped_dates"] == 3 and data["excluded_prs"] == 1
    assert data["closed_within_7d"] == 9
    assert data["closed_within_7d_reasons"] == {
        "completed": 1, "not_planned": 1, "duplicate": 2, "unknown": 5,
    }
    assert client.get(API + "/issues").json() == data
    assert calls == [REPO, REPO + "/issues"]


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
    data = client.get(API + "/releases").json()
    assert datetime.fromisoformat(data.pop("fetched_at")).tzinfo == UTC
    assert data == {
        "full_name": "octo/hello", "partial": False, "sample_size": 4,
        "releases_last_year": 3, "release_days_last_year": 3, "median_interval_seconds": 7 * DAY,
        "first_event_at": ago(15), "last_event_at": ago(1),
        "skipped_dates": 0, "has_more": False,
    }


def test_publication_days_count_distinct_utc_dates_inside_the_sample(monkeypatch):
    calls = []
    first = (NOW - timedelta(days=3)).replace(hour=23, minute=55, second=0, microsecond=0)
    local = timezone(timedelta(hours=2))

    def upstream(request):
        calls.append(request.url.path)
        if request.url.path == REPO + "/releases":
            # All three publications share a local date but cross midnight UTC.
            rows = [
                {**release(1), "published_at": (first + timedelta(minutes=m)).astimezone(local).isoformat()}
                for m in (15, 0, 10)
            ]
            rows.extend([release(366), release(-1), {**release(1), "published_at": None}])
            return httpx.Response(200, json=rows, headers={"Link": f'<{request.url}&page=2>; rel="next"'})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get(API + "/releases").json()
    assert data["partial"] and data["has_more"] and data["skipped_dates"] == 2
    assert data["sample_size"] == 4 and data["releases_last_year"] == 3
    assert data["release_days_last_year"] == 2
    assert data["median_interval_seconds"] == 450
    assert data["first_event_at"] == first.isoformat()
    assert client.get(API + "/releases").json() == data
    assert calls == [REPO, REPO + "/releases"]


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
    assert issue["closed_within_7d_reasons"] == {
        "completed": 0, "not_planned": 0, "duplicate": 0, "unknown": 0,
    }
    assert issue["items_scanned"] == issue["excluded_prs"] == issue["skipped_dates"] == 0
    assert issue["first_event_at"] is None and issue["last_event_at"] is None
    assert calls == [REPO]
    releases = client.get(API + "/releases").json()
    assert releases["releases_last_year"] == 1 and releases["median_interval_seconds"] is None
    assert releases["release_days_last_year"] == 1
    assert releases["first_event_at"] == releases["last_event_at"] == ago(2)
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
    if section == "issues":
        assert sum(data["closed_within_7d_reasons"].values()) == 0
    else:
        assert data["release_days_last_year"] == 0
    assert data["skipped_dates"] == 1 and data["has_more"] is False
    assert data["first_event_at"] is None and data["last_event_at"] is None


def test_issue_coverage_separates_pages_prs_and_invalid_dates(monkeypatch):
    def upstream(request):
        if request.url.path == REPO + "/issues":
            rows = [{"pull_request": {}}] * 97 + [
                {"created_at": ago(5), "closed_at": ago(2)},
                {"created_at": ago(8), "closed_at": None},
                {"created_at": ago(15), "closed_at": ago(7)},
            ]
            return httpx.Response(200, json=rows, headers={"Link": f'<{request.url}&page=2>; rel="next"'})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get(API + "/issues").json()
    assert data["items_scanned"] == 100 and data["excluded_prs"] == 97
    assert data["partial"] is True and data["has_more"] is True
    assert data["skipped_dates"] == 1 and data["sample_size"] == 2
    assert data["first_event_at"] == ago(7) and data["last_event_at"] == ago(2)
    assert data["median_close_seconds"] == 5.5 * DAY and data["closed_within_7d"] == 1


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


@pytest.mark.parametrize("valid_count", [0, 99])
def test_inverted_closure_is_counted_and_excluded_from_cached_sample(monkeypatch, valid_count):
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        if request.url.path == REPO + "/issues":
            rows = [{"created_at": ago(3), "closed_at": ago(4)}]
            rows.extend({"created_at": ago(10), "closed_at": ago(2)} for _ in range(valid_count))
            return httpx.Response(200, json=rows)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    response = client.get(API + "/issues")
    assert response.status_code == 200
    data = response.json()
    assert data["items_scanned"] == valid_count + 1 and data["sample_size"] == valid_count
    assert data["partial"] and data["skipped_dates"] == data["inverted"] == 1
    assert data["closed_within_7d"] == 0
    assert data["median_close_seconds"] == (8 * DAY if valid_count else None)
    assert data["first_event_at"] == data["last_event_at"] == (ago(2) if valid_count else None)
    assert client.get(API + "/issues").json() == data
    assert calls == [REPO, REPO + "/issues"]


def test_skipped_issue_dates_count_each_row_once(monkeypatch):
    def upstream(request):
        if request.url.path == REPO + "/issues":
            return httpx.Response(200, json=[
                {"pull_request": {}, "created_at": ago(1), "closed_at": ago(2)},
                {"created_at": ago(1), "closed_at": ago(2)},
                {"created_at": ago(2), "closed_at": None},
                {"created_at": ago(3), "closed_at": ago(-1)},
                {"created_at": ago(4), "closed_at": ago(2)},
            ])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get(API + "/issues").json()
    assert data["items_scanned"] == 5 and data["excluded_prs"] == 1
    assert data["skipped_dates"] == 3 and data["inverted"] == 1
    assert data["sample_size"] == data["closed_within_7d"] == 1
    assert data["median_close_seconds"] == 2 * DAY


@pytest.mark.parametrize("section, invalid", [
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
