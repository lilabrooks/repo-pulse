"""Offline tests for /api/repo/{owner}/{repo}: GitHub is fully mocked."""

from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from functools import partial
from threading import Barrier, Event

import httpx
import pytest
from fastapi.testclient import TestClient

from app import cache, cooldown, github, pulse
from app.main import app

client = TestClient(app)
TEST_TOKEN = "mock-token-never-display"

RECENT_PUSH = (datetime.now(UTC) - timedelta(days=2)).isoformat()
QUIET_PUSH = (datetime.now(UTC) - timedelta(days=30)).isoformat()
OLD_PUSH = (datetime.now(UTC) - timedelta(days=400)).isoformat()

REPO_INFO = {
    "full_name": "octo/hello",
    "visibility": "public",
    "private": False,
    "description": "A test repository",
    "html_url": "https://github.com/octo/hello",
    "stargazers_count": 420,
    "forks_count": 55,
    "subscribers_count": 17,
    "open_issues_count": 12,
    "archived": False,
    "license": {"spdx_id": "MIT"},
    "pushed_at": RECENT_PUSH,
}

RELEASE = {"tag_name": "v1.2.3", "name": "One point two three", "published_at": "2026-06-30T12:00:00Z"}


def fake_github(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/repos/octo/hello":
        return httpx.Response(200, json=REPO_INFO)
    if path == "/repos/octo/hello/pulls":
        if request.url.params["state"] == "closed":
            assert dict(request.url.params) == {
                "state": "closed", "sort": "updated", "direction": "desc", "per_page": "50",
            }
            return httpx.Response(200, json=[])
        assert dict(request.url.params) == {
            "state": "open", "sort": "updated", "direction": "asc", "per_page": "1",
        }
        link = '<https://api.github.com/repos/octo/hello/pulls?state=open&per_page=1&page=4&sort=updated>; rel="last"'
        return httpx.Response(200, json=[{"number": 1, "updated_at": QUIET_PUSH}], headers={"link": link})
    if path == "/repos/octo/hello/releases/latest":
        return httpx.Response(200, json=RELEASE)
    if path == "/repos/octo/hello/commits":
        assert "since" in dict(request.url.params)
        return httpx.Response(200, json=[{"sha": "a"}, {"sha": "b"}, {"sha": "c"}])
    if path == "/repos/octo/norelease/releases/latest":
        return httpx.Response(404, json={"message": "Not Found"})
    if path.startswith("/repos/octo/norelease"):
        if path.endswith("/pulls"):
            return httpx.Response(200, json=[])
        if path.endswith("/commits"):
            return httpx.Response(200, json=[])
        return httpx.Response(200, json={**REPO_INFO, "full_name": "octo/norelease",
                                         "html_url": "https://github.com/octo/norelease"})
    if path.startswith("/repos/octo/empty"):
        if path.endswith("/pulls"):
            return httpx.Response(200, json=[])
        if path.endswith("/releases/latest"):
            return httpx.Response(404, json={"message": "Not Found"})
        if path.endswith("/commits"):
            return httpx.Response(409, json={"message": "Git Repository is empty."})
        return httpx.Response(
            200,
            json={**REPO_INFO, "full_name": "octo/empty", "html_url": "https://github.com/octo/empty",
                  "open_issues_count": 0, "pushed_at": None},
        )
    if path.startswith("/repos/octo/attic"):
        if path.endswith("/pulls"):
            return httpx.Response(200, json=[])
        if path.endswith("/releases/latest"):
            return httpx.Response(200, json=RELEASE)
        if path.endswith("/commits"):
            return httpx.Response(200, json=[{"sha": "a"}])
        return httpx.Response(200, json={**REPO_INFO, "full_name": "octo/attic",
                                         "html_url": "https://github.com/octo/attic", "archived": True})
    if path.startswith("/repos/octo/slowdown"):
        if path.endswith("/commits"):
            return httpx.Response(
                403,
                json={"message": "API rate limit exceeded"},
                headers={"x-ratelimit-remaining": "0"},
            )
        if path.endswith("/pulls"):
            return httpx.Response(200, json=[])
        if path.endswith("/releases/latest"):
            return httpx.Response(404, json={"message": "Not Found"})
        return httpx.Response(200, json={**REPO_INFO, "full_name": "octo/slowdown",
                                         "html_url": "https://github.com/octo/slowdown"})
    if path.startswith("/repos/octo/badtoken"):
        return httpx.Response(401, json={"message": "Bad credentials"})
    if path.startswith("/repos/octo/missing"):
        return httpx.Response(404, json={"message": "Not Found"})
    if path.startswith("/repos/octo/limited"):
        return httpx.Response(
            403,
            json={"message": "API rate limit exceeded"},
            headers={"x-ratelimit-remaining": "0"},
        )
    raise AssertionError(f"unexpected GitHub call: {path}")


def use_fake_github(monkeypatch, handler=fake_github, *, authenticated=False):
    if authenticated:
        monkeypatch.setenv("GITHUB_TOKEN", TEST_TOKEN)
    else:
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    # Exercise real request headers while keeping every GitHub call offline.
    make_client = partial(github.make_client, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(github, "make_client", make_client)


@pytest.mark.parametrize("authenticated", [False, True])
def test_repo_summary_happy_path(monkeypatch, authenticated):
    use_fake_github(monkeypatch, authenticated=authenticated)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 200
    data = response.json()
    assert datetime.fromisoformat(data["fetched_at"]).tzinfo == UTC
    assert data["repo"]["full_name"] == "octo/hello"
    assert data["repo"]["stars"] == 420
    assert data["repo"]["forks"] == 55
    assert data["repo"]["watchers"] == 17
    assert data["repo"]["license"] == "MIT"
    assert data["issues"] == {"open_issues": 8, "open_prs": 4, "longest_inactivity_days": 30}
    assert data["release"]["tag"] == "v1.2.3"
    assert data["activity"]["commits_last_30d"] == 3
    assert data["activity"]["commits_undated"] == 3
    assert data["activity"]["commits_excluded"] == 0
    assert data["activity"]["daily_commits"] is None  # No timestamps in this sample.
    assert data["activity"]["active_days"] is None
    assert data["pulse"]["verdict"] == "active"


@pytest.mark.parametrize("relation, page, expected", [
    ("next", 2, {"open_prs": None, "open_prs_min": 2}),
    ("last", 13, {"open_prs": 13}),  # greater than the 12 combined open items
])
def test_uncertain_open_counts_do_not_invent_an_issue_total(monkeypatch, relation, page, expected):
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        if request.url.params.get("state") == "open":
            link = f'<{request.url}&page={page}>; rel="{relation}"'
            return httpx.Response(200, json=[{"updated_at": QUIET_PUSH}], headers={"Link": link})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get("/api/repo/octo/hello").json()
    assert data["issues"] == {**expected, "open_issues": None, "longest_inactivity_days": 30}
    assert len(calls) == 5


@pytest.mark.parametrize("rows, last", [([], ""), ([{}], ', <https://example.org/?page=1>; rel="last"')])
def test_inconsistent_open_pr_pagination_is_unusable(monkeypatch, rows, last):
    def upstream(request):
        if request.url.params.get("state") == "open":
            link = f'<{request.url}&page=2>; rel="next"' + last
            return httpx.Response(200, json=rows, headers={"Link": link})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 502 and response.json()["code"] == "github_response"


def test_activity_uses_rolling_days_and_only_linked_user_ids(monkeypatch):
    def upstream(request):
        if request.url.path.endswith("/releases/latest"):
            return httpx.Response(200, json={**RELEASE, "published_at": RECENT_PUSH})
        if request.url.path.endswith("/commits"):
            assert request.url.params["per_page"] == "100"
            start = datetime.fromisoformat(request.url.params["since"])
            user = {"type": "User", "id": 21, "login": "private-name"}
            authors = [user, None, {"type": "Bot"}, user, {**user, "id": 22}, {"type": "User", "id": True}]
            rows = [
                {"commit": {"committer": {"date": (start + timedelta(hours=hours)).isoformat()}},
                 "author": author}
                for author, hours in zip(authors, (719, 718, 700, 695, 24, 1), strict=True)
            ]
            return httpx.Response(200, json=rows)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 200 and "private-name" not in response.text
    data = response.json()
    assert data["release"]["age_days"] == 2
    activity = data["activity"]
    assert activity["commits_last_30d"] == 6 and activity["active_days"] == 3
    assert activity["daily_commits"] == [2] + [0] * 27 + [1, 3]
    assert activity["contributors"] == {
        "linked_authors": 2, "linked_commits": 3, "top_author_commits": 2,
        "bot_commits": 1, "unlinked_commits": 2,
    }


def test_commit_window_governs_counts_and_participation(monkeypatch):
    windows = []

    def upstream(request):
        if request.url.path.endswith("/commits"):
            start = datetime.fromisoformat(request.url.params["since"])
            end = datetime.fromisoformat(request.url.params["until"])
            windows.append(end)
            assert end - start == timedelta(days=30)
            tick = timedelta(microseconds=1)
            dates = [start - tick, start, start + tick, end, end + tick, None]
            rows = [
                {"commit": {"committer": {"date": stamp.isoformat() if stamp else None}},
                 "author": {"type": "User", "id": author}}
                for stamp, author in zip(dates, [1, 1, 2, 2, 1, 3], strict=True)
            ]
            return httpx.Response(200, json=rows)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get("/api/repo/octo/hello").json()
    assert windows == [datetime.fromisoformat(data["fetched_at"])]
    activity = data["activity"]
    assert activity["commits_last_30d"] == 3
    assert activity["commits_excluded"] == 3 and activity["commits_undated"] == 1
    assert activity["active_days"] is None and activity["daily_commits"] is None
    assert activity["contributors"] == {
        "linked_authors": 2, "linked_commits": 3, "top_author_commits": 2,
        "bot_commits": 0, "unlinked_commits": 0,
    }
    assert data["pulse"]["reasons"][-1] == "3 commits in the last 30 days"


@pytest.mark.parametrize("truncated", [False, True])
def test_full_commit_page_uses_next_link_without_fetching_it(monkeypatch, truncated):
    def upstream(request):
        if request.url.path.endswith("/commits"):
            headers = {"link": '<https://example.org/next>; rel="next"'} if truncated else {}
            row = {"commit": {"committer": {"date": RECENT_PUSH}}}
            return httpx.Response(200, json=[row] * 100, headers=headers)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get("/api/repo/octo/hello").json()
    assert data["activity"]["commits_last_30d"] == 100
    assert data["activity"]["commits_truncated"] is truncated
    assert data["activity"]["active_days"] == 1
    reason = "100+ commits" if truncated else "100 commits"
    assert data["pulse"]["reasons"][-1] == reason + " in the last 30 days"


@pytest.mark.parametrize("durations, expected", [([], None), ([0], 0), ([9, 2], 5.5), ([300, 1, 7], 7)])
def test_median_excludes_unmerged_closures(monkeypatch, durations, expected):
    def upstream(request):
        if request.url.params.get("state") == "closed":
            created = datetime.fromisoformat(QUIET_PUSH)
            rows = [
                {"created_at": QUIET_PUSH, "merged_at": (created + timedelta(seconds=d)).isoformat()}
                for d in durations
            ]
            return httpx.Response(200, json=[*rows, {"merged_at": None}])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get("/api/repo/octo/hello").json()
    created = datetime.fromisoformat(QUIET_PUSH)
    assert data["pull_requests"] == {
        "sample_size": len(durations) + 1, "partial": False,
        "merged": len(durations), "closed_unmerged": 1,
        "median_merge_seconds": expected,
        "author_breakdown": {
            "bot_prs": 0, "user_prs": 0, "unknown_prs": len(durations) + 1,
            "user_merged": 0, "user_median_merge_seconds": None,
        },
        "excluded": 0,
        "first_merge_at": (created + timedelta(seconds=min(durations))).isoformat() if durations else None,
        "last_merge_at": (created + timedelta(seconds=max(durations))).isoformat() if durations else None,
    }


def test_bot_heavy_pr_sample_keeps_overall_median_and_caches_only_aggregates(monkeypatch):
    calls = []
    user = {"type": "User", "login": "private-opener[bot]"}
    bot = {"type": "Bot", "login": "private-automation"}
    created = datetime.fromisoformat(QUIET_PUSH)
    rows = [
        {"user": bot, "created_at": QUIET_PUSH, "merged_at": (created + timedelta(minutes=10)).isoformat()}
    ] * 40
    rows.extend(
        {"user": user, "created_at": QUIET_PUSH, "merged_at": (created + timedelta(days=d)).isoformat()}
        for d in (25, 15, 20)
    )
    rows.extend([{"user": user, "merged_at": None}] * 7)

    def upstream(request):
        calls.append(request.url)
        if request.url.params.get("state") == "closed":
            return httpx.Response(200, json=rows, headers={"Link": '<https://example.org/next>; rel="next"'})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    response = client.get("/api/repo/octo/hello")
    prs = response.json()["pull_requests"]
    assert prs["sample_size"] == 50 and prs["partial"] is True
    assert prs["merged"] == 43 and prs["closed_unmerged"] == 7
    assert prs["median_merge_seconds"] == 600
    assert prs["author_breakdown"] == {
        "bot_prs": 40, "user_prs": 10, "unknown_prs": 0,
        "user_merged": 3, "user_median_merge_seconds": 20 * 86400,
    }
    assert user["login"] not in response.text and bot["login"] not in response.text
    assert cache.get("octo/hello") == response.json()
    assert client.get("/api/repo/OCTO/Hello").json() == response.json()
    assert len(calls) == 5


def test_pr_author_counts_follow_merge_exclusions_and_keep_unknowns(monkeypatch):
    def upstream(request):
        if request.url.params.get("state") == "closed":
            user = {"type": "User"}
            bot = {"type": "Bot"}
            rows = [
                {"user": user, "created_at": QUIET_PUSH, "merged_at": QUIET_PUSH},
                {"user": user, "created_at": QUIET_PUSH, "merged_at": "2099-01-01T00:00:00Z"},
                {"user": bot, "created_at": RECENT_PUSH, "merged_at": QUIET_PUSH},
                {"user": bot, "merged_at": None},
                {"user": None, "created_at": QUIET_PUSH, "merged_at": RECENT_PUSH},
                *({"user": author, "merged_at": None}
                  for author in ([], {}, {"type": []}, {"type": "user"}, {"type": "Organization"})),
            ]
            return httpx.Response(200, json=rows)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    prs = client.get("/api/repo/octo/hello").json()["pull_requests"]
    assert prs["partial"] is True and prs["excluded"] == 2 and prs["inverted"] == 1
    assert prs["sample_size"] == 8 and prs["merged"] == 2
    assert prs["author_breakdown"] == {
        "bot_prs": 1, "user_prs": 1, "unknown_prs": 6,
        "user_merged": 1, "user_median_merge_seconds": 0,
    }


@pytest.mark.parametrize("unmerged_users", [0, 1])
def test_no_user_median_when_only_bots_merge(monkeypatch, unmerged_users):
    def upstream(request):
        if request.url.params.get("state") == "closed":
            rows = [{"user": {"type": "Bot"}, "created_at": QUIET_PUSH, "merged_at": RECENT_PUSH}]
            rows.extend([{"user": {"type": "User"}, "merged_at": None}] * unmerged_users)
            return httpx.Response(200, json=rows)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    prs = client.get("/api/repo/octo/hello").json()["pull_requests"]
    assert prs["median_merge_seconds"] > 0
    assert prs["author_breakdown"] == {
        "bot_prs": 1, "user_prs": unmerged_users, "unknown_prs": 0,
        "user_merged": 0, "user_median_merge_seconds": None,
    }


@pytest.mark.parametrize("archived, verdict", [(False, "unknown"), (True, "archived")])
def test_future_push_and_merge_have_no_claim_on_current_activity(monkeypatch, archived, verdict):
    future = "2099-01-01T00:00:00Z"

    def upstream(request):
        if request.url.path == "/repos/octo/hello":
            return httpx.Response(200, json={**REPO_INFO, "pushed_at": future, "archived": archived})
        if request.url.params.get("state") == "closed":
            return httpx.Response(200, json=[
                {"created_at": QUIET_PUSH, "merged_at": future},
                {"created_at": "2025-02-01T12:00:00Z", "merged_at": "2025-02-02T11:00:00-01:00"},
                {"merged_at": None},
            ])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get("/api/repo/octo/hello").json()
    assert data["pulse"]["verdict"] == verdict
    if not archived:
        assert "future" in data["pulse"]["reasons"][0]
    assert data["pull_requests"] == {
        "sample_size": 2, "partial": True, "merged": 1, "closed_unmerged": 1,
        "median_merge_seconds": 86400, "excluded": 1,
        "author_breakdown": {
            "bot_prs": 0, "user_prs": 0, "unknown_prs": 2,
            "user_merged": 0, "user_median_merge_seconds": None,
        },
        "first_merge_at": "2025-02-02T12:00:00+00:00", "last_merge_at": "2025-02-02T12:00:00+00:00",
    }


@pytest.mark.parametrize("prs_enabled", [True, False])
def test_disabled_issue_tracker_is_distinct_from_zero_open_issues(monkeypatch, prs_enabled):
    def upstream(request):
        if request.url.path == "/repos/octo/hello":
            return httpx.Response(200, json={
                **REPO_INFO, "has_issues": False, "has_pull_requests": prs_enabled, "open_issues_count": 4,
            })
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get("/api/repo/octo/hello").json()
    assert data["issues"]["enabled"] is False and data["issues"]["open_issues"] is None
    assert data["issues"]["open_prs"] == (4 if prs_enabled else None)
    assert data["pull_requests"].get("enabled", True) is prs_enabled


@pytest.mark.parametrize("flag", [None, 0, "false"])
def test_invalid_issue_setting_rejects_summary_before_followup_calls(monkeypatch, flag):
    def upstream(request):
        assert request.url.path == "/repos/octo/hello"
        return httpx.Response(200, json={**REPO_INFO, "has_issues": flag})

    use_fake_github(monkeypatch, upstream)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 502 and response.json()["code"] == "github_response"
    assert cache.get("octo/hello") is None


@pytest.mark.parametrize("stamp", ["2022-04-01T120000Z", "2022-04-02T01:00:00+13:00"])
def test_release_timestamp_normalized_to_browser_readable_utc(monkeypatch, stamp):
    def upstream(request):
        if request.url.path.endswith("/releases/latest"):
            return httpx.Response(200, json={**RELEASE, "published_at": stamp})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get("/api/repo/octo/hello").json()
    assert data["release"]["published_at"] == "2022-04-01T12:00:00Z"
    fetched = datetime.fromisoformat(data["fetched_at"])
    assert data["release"]["age_days"] == (fetched - datetime(2022, 4, 1, 12, tzinfo=UTC)).days


def test_disabled_pull_requests_skip_both_lists_and_cache_public_summary(monkeypatch):
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        if request.url.path == "/repos/octo/hello":
            return httpx.Response(200, json={**REPO_INFO, "has_pull_requests": False})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get("/api/repo/octo/hello").json()
    assert data["pull_requests"] == {"enabled": False}
    assert data["issues"] == {"open_prs": None, "open_issues": None, "longest_inactivity_days": None}
    assert data["release"]["tag"] == "v1.2.3" and data["pulse"]["verdict"] == "active"
    assert client.get("/api/repo/octo/hello").json() == data
    assert calls == ["/repos/octo/hello", "/repos/octo/hello/releases/latest", "/repos/octo/hello/commits"]


@pytest.mark.parametrize("flag", [0, None, "false"])
def test_invalid_pull_request_setting_is_not_a_disabled_feature(monkeypatch, flag):
    use_fake_github(monkeypatch, lambda _: httpx.Response(200, json={**REPO_INFO, "has_pull_requests": flag}))
    assert client.get("/api/repo/octo/hello").json()["code"] == "github_response"


@pytest.mark.parametrize("failure, code", [
    (502, "github_unavailable"), (httpx.ReadTimeout, "github_timeout"),
    (httpx.ConnectTimeout, "github_timeout"),
    (httpx.ConnectError, "github_connection"),
    (httpx.RemoteProtocolError, "github_connection"),
])
def test_closed_pr_outage_preserves_summary_and_recovers_without_a_cache_hit(monkeypatch, failure, code):
    attempts = 0
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)

    def upstream(request):
        nonlocal attempts
        if request.url.params.get("state") == "closed":
            attempts += 1
            if attempts == 1:
                if failure == 502:
                    return httpx.Response(502, headers={"Retry-After": "35"})
                raise failure("hidden-transport-detail")
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    result = client.get("/api/repo/octo/hello")
    assert result.status_code == 200 and result.headers["Cache-Control"] == "no-store"
    data = result.json()
    assert data["issues"]["open_prs"] == 4 and data["issues"]["open_issues"] == 8
    assert data["pulse"]["verdict"] == "active" and data["release"]["tag"] == "v1.2.3"
    expected = {"error": code}
    if failure == 502:
        assert result.headers["Retry-After"] == "35"
        expected["retry_after_seconds"] = 35
    elif failure == httpx.ConnectTimeout:
        expected["phase"] = "connect"
    assert data["pull_requests"] == expected
    assert cache.get("octo/hello") is None
    if failure == 502:
        elapsed = 1.25
        early = client.get("/api/repo/OCTO/Hello")
        assert early.status_code == 502 and early.json()["code"] == "github_unavailable"
        assert int(early.headers["Retry-After"]) == early.json()["retry_after_seconds"] == 34
        assert attempts == 1
        elapsed = 35
    repaired = client.get("/api/repo/octo/hello").json()
    assert repaired["pull_requests"]["sample_size"] == 0
    assert cache.get("octo/hello") == repaired and attempts == 2


@pytest.mark.parametrize("closed_list", [False, True])
def test_malformed_redirect_is_never_a_partial_connection_failure(monkeypatch, closed_list):
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        if not closed_list or request.url.params.get("state") == "closed":
            # HTTPX wraps a malformed Location in RemoteProtocolError even
            # with follow_redirects=False. It must still block the summary.
            return httpx.Response(301, headers={"Location": "https://api.github.com:hidden/repos/octo/new"})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream, authenticated=True)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 502 and response.json()["code"] == "github_response"
    assert len(calls) == (5 if closed_list else 1)
    assert "hidden" not in response.text and TEST_TOKEN not in response.text
    assert cache.get("octo/hello") is None

    calls.clear()
    with httpx.Client(base_url=github.API_ROOT, transport=httpx.MockTransport(upstream)) as supplied:
        with pytest.raises(github.UnexpectedResponse):
            github.fetch_summary("octo", "hello", client=supplied)
    assert len(calls) == (5 if closed_list else 1)


@pytest.mark.parametrize("status, expected", [(401, 502), (403, 403), (404, 404), (429, 503)])
def test_closed_pr_access_and_quota_failures_still_block(monkeypatch, status, expected):
    def upstream(request):
        if request.url.params.get("state") == "closed":
            return httpx.Response(status)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream, authenticated=True)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == expected and cache.get("octo/hello") is None
    if status == 401:
        assert response.json()["code"] == "invalid_token"
    if status == 404:
        assert response.json() == {"detail": "repository not found"}


@pytest.mark.parametrize("other_rows", [[], [{"created_at": QUIET_PUSH, "merged_at": RECENT_PUSH}]])
def test_inverted_merge_excluded_from_sample_and_median(monkeypatch, other_rows):
    def upstream(request):
        if request.url.params.get("state") == "closed":
            return httpx.Response(200, json=[
                {"merged_at": QUIET_PUSH, "created_at": RECENT_PUSH}, *other_rows,
            ])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 200 and cache.get("octo/hello") is None
    sample = response.json()["pull_requests"]
    assert sample["partial"] and sample["excluded"] == sample["inverted"] == 1
    assert sample["sample_size"] == sample["merged"] == len(other_rows)
    assert sample["closed_unmerged"] == 0
    elapsed = datetime.fromisoformat(RECENT_PUSH) - datetime.fromisoformat(QUIET_PUSH)
    assert sample["median_merge_seconds"] == (elapsed.total_seconds() if other_rows else None)


@pytest.mark.parametrize("rows", [
    [{}], [None], [{"merged_at": RECENT_PUSH}], [{"merged_at": None}] * 51,
    [{"merged_at": "2026-01-01T00:00:00", "created_at": QUIET_PUSH}],
])
def test_malformed_closed_prs_recover_on_a_fresh_lookup(monkeypatch, rows):
    repaired = False

    def upstream(request):
        if request.url.params.get("state") == "closed" and not repaired:
            return httpx.Response(200, json=rows)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    failed = client.get("/api/repo/octo/hello")
    assert failed.status_code == 502 and failed.json()["code"] == "github_response"
    repaired = True
    assert client.get("/api/repo/octo/hello").status_code == 200


@pytest.mark.parametrize("stamp", [None, "2099-01-01T00:00:00Z"])
def test_unknown_analytics_dates_never_claim_activity_today(monkeypatch, stamp):
    def upstream(request):
        if request.url.params.get("state") == "open":
            return httpx.Response(200, json=[{"updated_at": stamp}])
        if request.url.path.endswith("/releases/latest"):
            return httpx.Response(200, json={**RELEASE, "published_at": stamp})
        if request.url.path.endswith("/commits"):
            return httpx.Response(200, json=[{"commit": {"committer": {"date": stamp}}}])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    data = client.get("/api/repo/octo/hello").json()
    assert data["issues"]["open_prs"] == 1 and data["issues"]["longest_inactivity_days"] is None
    assert data["release"]["age_days"] is None
    assert data["activity"]["daily_commits"] is None and data["activity"]["active_days"] is None
    if stamp is None:
        assert data["activity"]["commits_undated"] == 1
        assert "undated" in data["pulse"]["reasons"][-2]
        assert data["pulse"]["reasons"][-1] == "1 commit in the last 30 days"
    else:
        assert data["activity"]["commits_excluded"] == 1
        assert data["activity"]["commits_last_30d"] == 0
        assert data["activity"]["contributors"]["unlinked_commits"] == 0
        assert data["pulse"]["reasons"][-1] == "30-day commit count unavailable"


def test_fifth_request_obeys_shared_cooldown(monkeypatch):
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        if request.url.params.get("state") == "closed":
            return httpx.Response(429, headers={"Retry-After": "90"})
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    for _ in range(2):
        response = client.get("/api/repo/octo/hello")
        assert response.status_code == 503 and response.json()["code"] == "secondary_rate_limit"
    assert len(calls) == 5


@pytest.mark.parametrize("status, code", [(429, "secondary_rate_limit"), (403, "access_denied")])
def test_overlapping_lookups_share_one_failure_then_allow_retry(monkeypatch, status, code):
    started, joined = Event(), Event()
    calls = []
    now = 1000

    class ObservedFuture(Future):
        def result(self, timeout=None):
            joined.set()
            return super().result(timeout=5 if timeout is None else timeout)

    def upstream(request):
        calls.append(request.url.path)
        if len(calls) == 1:
            started.set()
            assert joined.wait(5), "Second lookup did not join the first"
            return httpx.Response(status, headers={"Retry-After": "37"} if status == 429 else {})
        return fake_github(request)

    monkeypatch.setattr(cache, "Future", ObservedFuture)
    monkeypatch.setattr(cooldown, "now", lambda: now)
    use_fake_github(monkeypatch, upstream, authenticated=True)
    url = "/api/repo/octo/hello"
    generation = cooldown.generation()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(client.get, url)
        assert started.wait(5)
        second = pool.submit(client.get, "/api/repo/Octo/HELLO")
        leader, follower = first.result(timeout=10), second.result(timeout=10)

    assert leader.status_code == follower.status_code == (503 if status == 429 else 403)
    assert leader.json() == follower.json() and leader.json()["code"] == code
    assert TEST_TOKEN not in leader.text
    if status == 429:
        assert leader.headers["Retry-After"] == follower.headers["Retry-After"] == "37"
        assert leader.json()["attempts"] == 1
        now += 7
        blocked = client.get(url)
        assert blocked.status_code == 503 and blocked.json()["retry_after_seconds"] == 30
        assert cooldown.generation() == generation + 1
        now += 30
    else:
        assert leader.json()["permission"] == "Metadata"
    assert calls == ["/repos/octo/hello"]
    assert client.get(url).status_code == 200
    assert len(calls) == 6


def test_summary_and_sections_can_check_visibility_concurrently(monkeypatch):
    metadata = Barrier(3, timeout=5)

    def upstream(request):
        if request.url.path == "/repos/octo/hello":
            metadata.wait()
        if request.url.path.endswith(("/issues", "/releases")):
            return httpx.Response(200, json=[])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    urls = [
        "/api/repo/octo/hello",
        "/api/maintenance/octo/hello/issues",
        "/api/maintenance/octo/hello/releases",
    ]
    with ThreadPoolExecutor(max_workers=3) as pool:
        summary, issues, releases = pool.map(client.get, urls, timeout=10)
    assert summary.json()["repo"]["full_name"] == "octo/hello"
    assert issues.json()["enabled"] is True
    assert releases.json()["releases_last_year"] == 0


def test_repo_without_release_returns_null_release(monkeypatch):
    use_fake_github(monkeypatch)
    response = client.get("/api/repo/octo/norelease")
    assert response.status_code == 200
    assert response.json()["release"] is None


def test_unknown_repo_maps_to_404(monkeypatch):
    use_fake_github(monkeypatch)
    response = client.get("/api/repo/octo/missing")
    assert response.status_code == 404
    assert response.json() == {"detail": "repository not found"}


@pytest.mark.parametrize(
    "metadata",
    [
        {**REPO_INFO, "visibility": "private", "private": True},
        {**REPO_INFO, "visibility": "internal"},
        {**REPO_INFO, "private": True},
        {"visibility": "public"},
        {"private": False},
        {"visibility": "public", "private": 0},
        [],
    ],
)
def test_authenticated_lookup_requires_explicit_public_metadata(monkeypatch, metadata):
    calls = []

    def accessible(request):
        assert "authorization" in request.headers
        calls.append(request.url.path)
        return httpx.Response(200, json=metadata)

    use_fake_github(monkeypatch, accessible, authenticated=True)
    for _ in range(2):
        response = client.get("/api/repo/octo/hello")
        assert response.status_code == 404
        assert response.json() == {"detail": "repository not found"}
    # No calls for pulls, releases or commits, and no cached error on retry.
    assert calls == ["/repos/octo/hello", "/repos/octo/hello"]


def test_rate_limit_maps_to_503_with_guidance(monkeypatch):
    use_fake_github(monkeypatch)
    response = client.get("/api/repo/octo/limited")
    assert response.status_code == 503
    assert response.json()["code"] == "primary_rate_limit"
    assert response.json()["authenticated"] is False
    assert "retry_after_seconds" not in response.json()
    assert "retry-after" not in response.headers
    detail = response.json()["detail"]
    assert "rate limit" in detail and "try again later" in detail.lower()
    assert "at least one minute" in detail.lower()
    assert "set GITHUB_TOKEN" in detail and ".env" in detail and "make run" in detail
    assert "remove" not in detail


@pytest.mark.parametrize("authenticated", [False, True])
def test_primary_limit_guidance_depends_on_auth(monkeypatch, authenticated):
    def limited(request):
        assert ("authorization" in request.headers) == authenticated
        return httpx.Response(
            429, headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "4102444800"}
        )

    use_fake_github(monkeypatch, limited, authenticated=authenticated)
    response = client.get("/api/repo/octo/limited")
    assert response.status_code == 503
    assert response.json()["code"] == "primary_rate_limit"
    assert response.json()["authenticated"] is authenticated
    assert response.json()["retry_after_seconds"] == int(response.headers["retry-after"]) > 0
    detail = response.json()["detail"]
    assert "try again" in detail.lower() and "2100-01-01 00:00:00 UTC" in detail
    assert ("GITHUB_TOKEN" in detail) == (not authenticated)
    assert ("reload the dashboard" in detail) == (not authenticated)
    assert TEST_TOKEN not in response.text


@pytest.mark.parametrize(
    "status, headers, message, wait",
    [
        (403, {"Retry-After": "75", "X-RateLimit-Remaining": "12"}, "", "75 seconds"),
        (403, {}, "You have exceeded a secondary rate limit.", "1 minute"),
        (429, {"Retry-After": "75"}, "", "75 seconds"),
        (429, {"Retry-After": "-1", "X-RateLimit-Reset": "invalid"}, "", "1 minute"),
    ],
)
def test_secondary_limit_explains_wait(monkeypatch, status, headers, message, wait):
    def throttled(request):
        return httpx.Response(
            status, headers=headers, json={"message": message + " private detail"}
        )

    use_fake_github(monkeypatch, throttled)
    response = client.get("/api/repo/octo/limited")
    assert response.status_code == 503
    assert response.json()["code"] == "secondary_rate_limit"
    seconds = 60 if wait == "1 minute" else 75
    assert response.json()["retry_after_seconds"] == int(response.headers["retry-after"]) == seconds
    detail = response.json()["detail"]
    assert "secondary rate limit" in detail and f"wait at least {wait}" in detail.lower()
    assert "double" in detail.lower()
    assert "GITHUB_TOKEN" not in detail and "private detail" not in detail


def test_secondary_limit_with_exhausted_quota_respects_both_waits(monkeypatch):
    def throttled(request):
        return httpx.Response(
            403,
            headers={
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": "4102444800",
                "Retry-After": "75",
            },
            json={"message": "You have exceeded a secondary rate limit."},
        )

    use_fake_github(monkeypatch, throttled)
    response = client.get("/api/repo/octo/limited")
    assert response.status_code == 503
    assert response.json()["code"] == "secondary_rate_limit"
    assert response.json()["retry_after_seconds"] == int(response.headers["retry-after"]) > 75
    detail = response.json()["detail"]
    assert "75 seconds" in detail and "2100-01-01 00:00:00 UTC" in detail
    assert "whichever is later" in detail and "GITHUB_TOKEN" not in detail


@pytest.mark.parametrize("reset, retry, waits", [
    (600, 75, (600, 150, 300, 600)),
    (15, None, (60, 120)),
    (600, None, (600, 120)),
    (30, 75, (75, 150)),
    (-15, None, (60, 120)),
    (600, 1800, (1800, 1800)),
])
def test_combined_limit_keeps_primary_reset_out_of_secondary_history(monkeypatch, reset, retry, waits):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    calls = []

    def throttled(request):
        calls.append(request.url.path)
        headers = {}
        if len(calls) == 1:
            headers = {
                "Date": "Fri, 15 Jan 2027 08:00:00 GMT",
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(1800000000 + reset),
            }
        if retry is not None:
            headers["Retry-After"] = str(retry)
        return httpx.Response(403, headers=headers, json={"message": "Secondary rate limit"})

    use_fake_github(monkeypatch, throttled)
    for attempt, seconds in enumerate(waits, start=1):
        limited = client.get("/api/repo/octo/limited")
        assert limited.status_code == 503
        body = limited.json()
        assert body["code"] == "secondary_rate_limit"
        assert body["attempts"] == attempt and body["stop"] is (attempt >= 4)
        assert body["retry_after_seconds"] == int(limited.headers["Retry-After"]) == seconds
        if attempt == 1 and reset == 15:
            assert "60 seconds" in body["detail"] and "08:00:15 UTC" in body["detail"]
        elapsed += seconds - 1
        blocked = client.get("/api/repo/octo/other")
        assert blocked.status_code == 503 and blocked.headers["Retry-After"] == "1"
        assert blocked.json()["attempts"] == attempt and len(calls) == attempt
        elapsed += 1


@pytest.mark.parametrize("skew", [-3600, 3600])
def test_primary_reset_uses_upstream_date_despite_local_clock_skew(monkeypatch, skew):
    upstream = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=skew)
    headers = {
        "Date": format_datetime(upstream, usegmt=True),
        "X-RateLimit-Remaining": "0",
        "X-RateLimit-Reset": str(int(upstream.timestamp()) + 600),
        "Retry-After": "20",
    }
    use_fake_github(monkeypatch, lambda _: httpx.Response(403, headers=headers))
    response = client.get("/api/repo/octo/limited")
    assert response.json()["retry_after_seconds"] == 600
    assert response.headers["retry-after"] == "600"


def test_malformed_response_date_falls_back_to_current_time(monkeypatch):
    headers = {
        "Date": "not an HTTP date",
        "X-RateLimit-Remaining": "0",
        "X-RateLimit-Reset": str(int(datetime.now(UTC).timestamp()) + 600),
    }
    use_fake_github(monkeypatch, lambda _: httpx.Response(403, headers=headers))
    response = client.get("/api/repo/octo/limited")
    assert 595 <= response.json()["retry_after_seconds"] <= 600


def test_retry_after_can_outlast_primary_reset(monkeypatch):
    def limited(request):
        reset = int(datetime.now(UTC).timestamp()) + 30
        return httpx.Response(
            429,
            headers={
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(reset),
                "Retry-After": "90",
            },
        )

    use_fake_github(monkeypatch, limited)
    response = client.get("/api/repo/octo/limited")
    assert response.status_code == 503
    assert response.json()["code"] == "primary_rate_limit"
    assert response.json()["retry_after_seconds"] == 90
    assert response.headers["retry-after"] == "90"


@pytest.mark.parametrize(
    "suffix, permission",
    [
        ("", None),
        ("", "Metadata"),
        ("/pulls", "Pull requests"),
        ("/releases/latest", "Contents"),
        ("/commits", "Contents"),
    ],
)
def test_permission_denial_is_not_a_rate_limit(monkeypatch, suffix, permission):
    def denied(request):
        if request.url.path != "/repos/octo/hello" + suffix:
            return fake_github(request)
        return httpx.Response(403, json={"message": "Resource not accessible by integration"})

    use_fake_github(monkeypatch, denied, authenticated=permission is not None)
    with TestClient(app, raise_server_exceptions=False) as api:
        response = api.get("/api/repo/octo/hello")
    assert response.is_error and response.status_code != 503
    assert "rate limit" not in response.text.lower()
    assert response.status_code == 403 and response.json()["code"] == "access_denied"
    assert response.json()["authenticated"] is (permission is not None)
    assert response.json().get("permission") == permission
    detail = response.json()["detail"]
    assert "public" in detail and "signed out" in detail
    assert "Resource not accessible" not in response.text and TEST_TOKEN not in response.text
    if permission:
        assert "GITHUB_TOKEN" in detail and f"read access to {permission}" in detail
        assert "remove" in detail and "make run" in detail
    else:
        assert "GITHUB_TOKEN" not in detail and "contact" in detail


@pytest.mark.parametrize(
    "status, suffix",
    [(500, ""), (502, "/pulls"), (503, "/releases/latest"), (504, "/commits")],
)
def test_github_outage_can_be_retried_manually(monkeypatch, status, suffix):
    failed = False
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    calls = []

    def outage(request):
        nonlocal failed
        calls.append(request.url.path)
        if request.url.path == "/repos/octo/hello" + suffix and not failed:
            failed = True
            headers = {"Retry-After": "45"} if status == 503 else {}
            return httpx.Response(status, headers=headers, text="private upstream data")
        return fake_github(request)

    use_fake_github(monkeypatch, outage, authenticated=True)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 502 and response.json()["code"] == "github_unavailable"
    if status == 503:
        assert response.json()["retry_after_seconds"] == int(response.headers["retry-after"]) == 45
        first_calls = calls.copy()
        for elapsed, remaining in [(1.25, 44), (44.99, 1)]:
            blocked = client.get("/api/repo/octo/hello")
            assert blocked.status_code == 502 and blocked.json()["code"] == "github_unavailable"
            assert int(blocked.headers["retry-after"]) == blocked.json()["retry_after_seconds"] == remaining
            assert calls == first_calls
        elapsed = 45
    else:
        assert "retry_after_seconds" not in response.json()
        assert "retry-after" not in response.headers
    detail = response.json()["detail"]
    assert "GitHub Status" in detail
    assert ("45 seconds" if status == 503 else "try again") in detail.lower()
    assert "private upstream data" not in response.text and TEST_TOKEN not in response.text
    assert "GITHUB_TOKEN" not in detail
    # The original request surfaced the error. Only this fresh lookup recovers.
    assert client.get("/api/repo/octo/hello").status_code == 200


@pytest.mark.parametrize(
    "error, status, code, remedy",
    [
        (httpx.ReadTimeout, 504, "github_timeout", "GitHub Status"),
        (httpx.ConnectError, 502, "github_connection", "api.github.com"),
        (httpx.RemoteProtocolError, 502, "github_connection", "api.github.com"),
    ],
)
def test_transport_failures_give_safe_guidance(monkeypatch, error, status, code, remedy):
    def interrupted(request):
        if request.url.path.endswith("/commits"):
            raise error("private transport detail", request=request)
        return fake_github(request)

    use_fake_github(monkeypatch, interrupted, authenticated=True)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == status and response.json()["code"] == code
    detail = response.json()["detail"]
    assert remedy in detail and "try again" in detail.lower()
    assert "private transport detail" not in response.text and TEST_TOKEN not in response.text


@pytest.mark.parametrize("status", [200, 422])
def test_unexpected_github_response_suggests_checking_url(monkeypatch, status):
    def unexpected(request):
        return httpx.Response(status, text="private non-JSON content")

    use_fake_github(monkeypatch, unexpected)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 502 and response.json()["code"] == "github_response"
    detail = response.json()["detail"]
    assert "URL" in detail and "try again" in detail.lower()
    assert "private non-JSON content" not in response.text


def test_empty_repo_is_dormant_with_no_pushes(monkeypatch):
    use_fake_github(monkeypatch)
    response = client.get("/api/repo/octo/empty")
    assert response.status_code == 200
    data = response.json()
    assert data["activity"] == {
        "commits_last_30d": 0, "last_push": None, "commits_truncated": False,
        "commits_undated": 0, "commits_excluded": 0,
        "daily_commits": [0] * 30, "active_days": 0,
        "contributors": {
            "linked_authors": 0, "linked_commits": 0, "top_author_commits": 0,
            "bot_commits": 0, "unlinked_commits": 0,
        },
    }
    assert data["issues"]["longest_inactivity_days"] is None
    assert data["pull_requests"] == {
        "sample_size": 0, "partial": False, "merged": 0, "closed_unmerged": 0, "median_merge_seconds": None,
        "excluded": 0, "first_merge_at": None, "last_merge_at": None,
        "author_breakdown": {
            "bot_prs": 0, "user_prs": 0, "unknown_prs": 0,
            "user_merged": 0, "user_median_merge_seconds": None,
        },
    }
    assert data["release"] is None
    assert data["pulse"]["verdict"] == "dormant"
    assert "no recorded pushes" in data["pulse"]["reasons"]


def test_archived_repo_verdict_overrides_recent_activity(monkeypatch):
    use_fake_github(monkeypatch)
    response = client.get("/api/repo/octo/attic")
    assert response.status_code == 200
    data = response.json()
    assert data["repo"]["archived"] is True
    assert data["pulse"]["verdict"] == "archived"
    assert data["pulse"]["reasons"] == ["repository is archived and read-only"]


def test_rate_limit_during_commit_fetch_maps_to_503(monkeypatch):
    use_fake_github(monkeypatch)
    response = client.get("/api/repo/octo/slowdown")
    assert response.status_code == 503
    assert "GITHUB_TOKEN" in response.json()["detail"]
    assert "try again" in response.json()["detail"].lower()


def test_bad_token_maps_to_502_with_guidance(monkeypatch):
    use_fake_github(monkeypatch, authenticated=True)
    response = client.get("/api/repo/octo/badtoken")
    assert response.status_code == 502
    assert response.json()["code"] == "invalid_token"
    detail = response.json()["detail"]
    assert "GITHUB_TOKEN" in detail and "replace or remove" in detail.lower()
    assert ".env" in detail and "shell" in detail
    assert "restart" in detail and "make run" in detail
    assert "rate limit" not in detail and TEST_TOKEN not in response.text


def test_401_without_credentials_does_not_blame_token(monkeypatch):
    use_fake_github(monkeypatch)
    response = client.get("/api/repo/octo/badtoken")
    assert response.status_code == 502
    assert response.json()["code"] == "authentication_required"
    assert "anonymous" in response.json()["detail"].lower()
    assert "rejected" not in response.text.lower()


def test_pulse_quiet_when_push_within_90_days():
    summary = {
        "repo": {"archived": False},
        "activity": {"last_push": QUIET_PUSH, "commits_last_30d": 0},
    }
    assert pulse.verdict(summary)["verdict"] == "quiet"


def test_pulse_archived_overrides_activity():
    summary = {
        "repo": {"archived": True},
        "activity": {"last_push": RECENT_PUSH, "commits_last_30d": 9},
    }
    assert pulse.verdict(summary)["verdict"] == "archived"


def test_pulse_dormant_when_push_is_old():
    summary = {
        "repo": {"archived": False},
        "activity": {"last_push": OLD_PUSH, "commits_last_30d": 0},
    }
    result = pulse.verdict(summary)
    assert result["verdict"] == "dormant"
    assert any("last push" in reason for reason in result["reasons"])


@pytest.mark.parametrize("address", [
    "octo/" + "r" * 256, "o" * 256 + "/name",
    "octo/r%0a", "%2e%2e/user", "octo/%2e", "o%2Fbad/name", "octo/r%3Fquery",
    "octo/%252e%252e", "octo/r%5Cpath", "octo/has%20space", "octo/", "octo//bad",
])
def test_invalid_repository_never_reads_cache_or_calls_github(monkeypatch, address):
    from app import cache

    def unexpected(*args, **kwargs):
        pytest.fail("Invalid input must stop before cache access and upstream calls")

    monkeypatch.setattr(cache, "get", unexpected)
    monkeypatch.setattr(github, "make_client", unexpected)
    response = client.get("/api/repo/" + address)
    assert response.status_code == 400
    assert response.json() == {
        "code": "invalid_repository",
        "detail": "Check the owner and repository name. Use owner/repo.",
    }


@pytest.mark.parametrize("suffix, changes", [
    ("", {"stargazers_count": None}),
    ("", {"forks_count": -1}),
    ("", {"subscribers_count": True}),
    ("", {"open_issues_count": None}),
    ("", {"archived": "no"}),
    ("", {"pushed_at": "2026-01-05"}),
    ("", {"pushed_at": "not-a-date"}),
    ("", {"pushed_at": "2026-01-01Z12:00:00Z"}),
    ("", {"pushed_at": "0001-01-01T00:00:00+01:00"}),
    ("", {"html_url": "https://github.com/octo/different"}),
    ("", {"full_name": "octo/.."}),
    ("", {"html_url": "https://github.com.example.org/octo/hello"}),
    ("", {"html_url": "javascript:void(0)"}),
    ("", {"license": ["private upstream data"]}),
    ("", {"license": {"spdx_id": 123}}),
    ("", {"description": {"text": "private upstream data"}}),
    ("/releases/latest", {"tag_name": None}),
    ("/releases/latest", {"name": False}),
    ("/releases/latest", {"published_at": 123}),
])
def test_unusable_summary_is_not_cached(monkeypatch, suffix, changes):
    calls = []
    repaired = False

    def malformed(request):
        calls.append(request.url.path)
        if not repaired and request.url.path == "/repos/octo/hello" + suffix:
            fields = RELEASE if suffix else REPO_INFO
            return httpx.Response(200, json={**fields, **changes})
        return fake_github(request)

    use_fake_github(monkeypatch, malformed)
    failed = client.get("/api/repo/octo/hello")
    assert failed.status_code == 502 and failed.json()["code"] == "github_response"
    assert "GitHub Status" in failed.json()["detail"]
    assert "private upstream data" not in failed.text
    assert len(calls) == (3 if suffix else 1)
    repaired = True
    calls.clear()
    recovered = client.get("/api/repo/octo/hello")
    assert recovered.status_code == 200 and recovered.json()["repo"]["stars"] == 420
    assert len(calls) == 5
