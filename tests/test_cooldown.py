"""Exercise shared quota and per-operation service waits with a deterministic clock."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app import cache, cooldown
from app import clock as system_clock
from app.main import app
from tests.test_repo_api import fake_github, use_fake_github

client = TestClient(app)


@pytest.mark.parametrize("failure", ["partial", "hard", "issues", "releases"])
@pytest.mark.parametrize("first_name", ["old", "hello"])
def test_verified_rename_shares_the_operation_wait_in_both_directions(monkeypatch, failure, first_name):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    calls = []
    section = failure in ("issues", "releases")

    def url(name):
        if section:
            return f"/api/maintenance/octo/{name}/{failure}"
        return f"/api/repo/octo/{name}"

    def upstream(request):
        path = request.url.path
        calls.append(path)
        if path == "/repos/octo/old":
            return httpx.Response(301, headers={"Location": "/repos/octo/hello"})
        if elapsed < 35 and (
            (failure == "partial" and request.url.params.get("state") == "closed")
            or (failure == "hard" and path.endswith("/releases/latest"))
            or (section and path.endswith("/" + failure))
        ):
            return httpx.Response(503, headers={"Retry-After": "35"})
        if path.endswith(("/issues", "/releases")):
            return httpx.Response(200, json=[])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    first = client.get(url(first_name))
    assert first.status_code == (200 if failure == "partial" else 502)
    assert first.headers["Retry-After"] == "35"
    calls.clear()
    elapsed = 1.25
    other = "old" if first_name == "hello" else "HELLO"
    early = client.get(url(other))
    assert early.status_code == 502 and early.json()["code"] == "github_unavailable"
    assert early.json()["retry_after_seconds"] == int(early.headers["Retry-After"]) == 34
    # Only an unknown old name needs the redirect and public metadata check.
    assert calls == (["/repos/octo/old", "/repos/octo/hello"] if other == "old" else [])
    calls.clear()
    elapsed = 34.5
    for name in ("old", "hello"):
        assert client.get(url(name)).headers["Retry-After"] == "1"
    assert not calls
    # An independent section is still available and does not lift the wait.
    free = "issues" if failure == "releases" else "releases"
    assert client.get(f"/api/maintenance/octo/old/{free}").status_code == 200
    assert client.get(url("hello")).status_code == 502
    elapsed = 35
    assert client.get(url("old")).status_code == 200


def test_redirect_alone_neither_shares_a_wait_nor_discloses_a_private_destination(monkeypatch):
    def upstream(request):
        if request.url.path == "/repos/octo/old":
            return httpx.Response(301, headers={"Location": "/repos/octo/hello"})
        return httpx.Response(200, json={"private": True, "visibility": "private"})

    use_fake_github(monkeypatch, upstream, authenticated=True)
    cooldown.service_wait("octo/hello", retry_after=30)
    response = client.get("/api/repo/octo/old")
    assert response.status_code == 404 and response.json() == {"detail": "repository not found"}
    assert cooldown.service_wait("octo/old") is None


def test_service_wait_still_precedes_local_token_validation(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "malformed token")
    cooldown.service_wait("octo/hello", retry_after=30)
    assert client.get("/api/repo/octo/hello").json()["code"] == "github_unavailable"
    assert client.get("/api/repo/octo/other").json()["code"] == "invalid_token"


def test_rename_wait_tracks_concurrent_extension_and_forgets_expired_alias(monkeypatch):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    cooldown.service_wait("octo/old", canonical="octo/hello", retry_after=10)
    # An in-flight request by canonical name finishes later.
    elapsed = 0.5
    cooldown.service_wait("octo/hello", retry_after=10)
    elapsed = 10
    assert cooldown.service_wait("octo/old") == 1
    elapsed = 10.5
    assert cooldown.service_wait("octo/old") is None
    cooldown.service_wait("octo/hello", retry_after=30)
    assert cooldown.service_wait("octo/old") is None
    assert cooldown.service_wait("octo/hello") == 30


def test_service_wait_only_blocks_the_failed_section_and_repository(monkeypatch):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    calls = []

    def upstream(request):
        path = request.url.path
        calls.append(path)
        if path == "/repos/octo/hello/issues" and calls.count(path) == 1:
            return httpx.Response(503, headers={"Retry-After": "30"})
        if path.endswith(("/issues", "/releases")):
            return httpx.Response(200, json=[])
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    section = "/api/maintenance/octo/hello/issues"
    assert client.get(section).status_code == 502
    assert client.get("/api/repo/octo/hello").status_code == 200
    assert client.get("/api/maintenance/octo/hello/releases").status_code == 200
    assert client.get("/api/maintenance/octo/empty/issues").status_code == 200
    before = calls.copy()
    elapsed = 10.1
    early = client.get("/api/maintenance/Octo/HELLO/issues")
    assert early.status_code == 502 and early.json()["code"] == "github_unavailable"
    assert int(early.headers["Retry-After"]) == early.json()["retry_after_seconds"] == 20
    assert calls == before
    elapsed = 30
    assert client.get(section).status_code == 200


def test_service_wait_for_verification_leaves_local_checks_and_lookups_available(monkeypatch):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    attempts = 0

    def upstream(request):
        nonlocal attempts
        if request.url.path == "/user":
            attempts += 1
            if attempts == 1:
                return httpx.Response(502, headers={"Retry-After": "12"})
            return httpx.Response(200, json={"id": 1})
        return fake_github(request)

    def verify():
        return client.post("/api/auth/verify", headers={"X-Repo-Pulse": "verify"})

    use_fake_github(monkeypatch, upstream, authenticated=True)
    assert verify().status_code == 502
    assert client.get("/api/auth/status").json() == {"status": "configured"}
    assert client.get("/api/repo/octo/hello").status_code == 200
    with monkeypatch.context() as anonymous:
        anonymous.delenv("GITHUB_TOKEN")
        assert verify().json() == {"status": "anonymous"}
    elapsed = 11.75
    blocked = verify()
    assert blocked.status_code == 502 and blocked.json()["code"] == "github_unavailable"
    assert int(blocked.headers["Retry-After"]) == blocked.json()["retry_after_seconds"] == 1
    assert attempts == 1
    elapsed = 12
    assert verify().json() == {"status": "verified"} and attempts == 2


def test_service_wait_and_quota_expire_independently_without_resetting_streak(monkeypatch):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        return httpx.Response(429)

    use_fake_github(monkeypatch, upstream)
    cache.put("octo/hello", {"stars": 1})
    cooldown.service_wait("octo/hello", retry_after=20)
    cooldown.service_wait("octo/empty", retry_after=5)
    cooldown.record(True, 10)
    assert client.get("/api/repo/octo/hello").json() == {"stars": 1}
    assert client.get("/api/repo/octo/empty").status_code == 502
    elapsed = 5
    limited = client.get("/api/repo/octo/empty")
    assert limited.status_code == 503 and limited.json()["retry_after_seconds"] == 5
    elapsed = 10
    cache.clear()
    assert client.get("/api/repo/octo/hello").status_code == 502
    assert calls == []
    assert client.get("/api/repo/octo/empty").json()["attempts"] == 2
    assert calls == ["/repos/octo/empty"]


def test_failed_closed_pr_sample_does_not_reset_secondary_streak(monkeypatch):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)

    def upstream(request):
        if request.url.path == "/repos/octo/limited":
            return httpx.Response(429, headers={"Retry-After": "75"})
        if request.url.params.get("state") == "closed":
            return httpx.Response(502)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    first = client.get("/api/repo/octo/limited")
    assert first.status_code == 503 and first.json()["attempts"] == 1
    assert first.json()["retry_after_seconds"] == 75
    elapsed = 75
    partial = client.get("/api/repo/octo/hello")
    assert partial.status_code == 200
    assert partial.json()["pull_requests"] == {"error": "github_unavailable"}
    second = client.get("/api/repo/octo/limited")
    assert second.status_code == 503 and second.json()["attempts"] == 2
    assert second.json()["retry_after_seconds"] == int(second.headers["Retry-After"]) == 150


def test_concurrent_service_responses_keep_longest_deadline_and_reclaim_expired_keys(monkeypatch):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    cooldown.service_wait("verify", retry_after=10)
    elapsed = 0.5
    barrier = Barrier(3)

    def update(delay):
        barrier.wait(timeout=5)
        cooldown.service_wait("verify", retry_after=delay)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(update, [10, 3, 8]))
    elapsed = 10
    assert cooldown.service_wait("verify") == 1
    elapsed = 10.5
    assert cooldown.service_wait("other/repo") is None
    assert not cooldown._service_until and not cooldown._expiries


def test_service_expiry_is_immediate_even_beyond_cleanup_budget(monkeypatch):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    for index in range(cooldown.SERVICE_CLEANUP_LIMIT):
        cooldown.service_wait(f"octo/repo-{index}", retry_after=1)
    cooldown.service_wait("octo/hello", retry_after=2)
    elapsed = 2
    assert cooldown.service_wait("octo/hello") is None
    assert len(cooldown._expiries) == 1
    assert cooldown.service_wait("octo/hello", retry_after=3) == 3
    assert len(cooldown._expiries) == 1


def test_shared_wait_does_not_count_blocked_calls_or_cache_hits(monkeypatch):
    clock = 0
    monkeypatch.setattr(cooldown, "now", lambda: clock)
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        if request.url.path == "/repos/octo/slow":
            return httpx.Response(429)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream, authenticated=True)
    assert client.get("/api/repo/octo/hello").status_code == 200
    for attempt, delay in enumerate([60, 120, 240, 480, 900, 900], start=1):
        limited = client.get("/api/repo/octo/slow")
        assert limited.status_code == 503
        assert limited.json()["attempts"] == attempt
        assert limited.json()["stop"] == (attempt >= 4)
        if attempt >= 4:
            assert "Stop retrying" in limited.json()["detail"]
            assert "before retrying" not in limited.json()["detail"]
        assert limited.json()["retry_after_seconds"] == delay
        assert client.get("/api/repo/octo/hello").status_code == 200
        assert client.get("/api/auth/status").json() == {"status": "configured"}
        clock += 1.25
        blocked = client.post("/api/auth/verify", headers={"X-Repo-Pulse": "verify"})
        assert blocked.status_code == 503
        assert blocked.json()["authenticated"] is True
        assert blocked.json()["attempts"] == attempt
        assert int(blocked.headers["retry-after"]) == delay - 1
        assert len(calls) == 5 + attempt
        clock += delay - 1.25
    assert client.get("/api/repo/octo/empty").status_code == 200
    assert client.get("/api/repo/octo/slow").json()["attempts"] == 1


def test_verified_token_clears_secondary_streak(monkeypatch):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)

    def upstream(request):
        if request.url.path == "/user":
            return httpx.Response(200, json={"id": 1})
        return httpx.Response(429)

    use_fake_github(monkeypatch, upstream, authenticated=True)
    assert client.get("/api/repo/octo/slow").json()["retry_after_seconds"] == 60
    elapsed = 60
    verified = client.post("/api/auth/verify", headers={"X-Repo-Pulse": "verify"})
    assert verified.json() == {"status": "verified"}
    again = client.get("/api/repo/octo/slow").json()
    assert again["attempts"] == 1 and again["retry_after_seconds"] == 60


def test_primary_exhaustion_interrupts_consecutive_secondary_limits(monkeypatch):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    cooldown.record(True, 3)
    elapsed = 3
    cooldown.record(False, 10)
    elapsed = 13
    assert cooldown.record(True, 3).attempts == 1


@pytest.mark.parametrize("primary_first", [False, True])
@pytest.mark.parametrize("primary_delay", [10, 100])
def test_overlapping_quota_preserves_secondary_stop_and_longest_deadline(
    monkeypatch, primary_first, primary_delay,
):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    use_fake_github(monkeypatch, lambda request: pytest.fail("spent quota during a wait"))
    for delay in (3, 6, 12):
        assert cooldown.record(True, 3).seconds == delay
        elapsed += delay

    # Two requests already in flight fail in either order on the fourth attempt.
    if primary_first:
        cooldown.record(False, primary_delay)
        overlap = cooldown.record(True, 3)
    else:
        cooldown.record(True, 3)
        overlap = cooldown.record(False, primary_delay)
    deadline = max(24, primary_delay)
    assert overlap == cooldown.Wait(True, deadline, 4)
    elapsed += deadline - 0.5
    blocked = client.get("/api/repo/octo/other")
    assert blocked.status_code == 503
    error = blocked.json()
    assert error["code"] == "secondary_rate_limit"
    assert error["stop"] is True and error["attempts"] == 4
    assert error["retry_after_seconds"] == int(blocked.headers["Retry-After"]) == 1
    elapsed += 0.5
    assert cooldown.active() is None
    # A longer primary deadline must not inflate subsequent secondary backoff.
    assert cooldown.record(True, 3) == cooldown.Wait(True, 48, 5)


def test_fractional_clock_does_not_inflate_whole_second_waits(monkeypatch):
    # With this clock, (at + 600) - at evaluates to 600.0000000000001.
    elapsed = 1000.0003
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    assert cooldown.record(False, 600).seconds == 600
    assert cooldown.active().seconds == 600
    assert cooldown.service_wait("summary", retry_after=600) == 600
    elapsed += 0.001
    assert cooldown.active().seconds == cooldown.service_wait("summary") == 600
    elapsed = 1000.0003 + 600
    assert cooldown.active() is cooldown.service_wait("summary") is None


def test_fractional_overlap_keeps_later_deadline(monkeypatch):
    elapsed = 0
    monkeypatch.setattr(cooldown, "now", lambda: elapsed)
    cooldown.record(True, 3)
    elapsed = 0.9
    assert cooldown.record(True, 3).attempts == 1
    elapsed = 3.01
    assert cooldown.active().seconds == 1
    elapsed = 3.9
    assert cooldown.active() is None
    assert cooldown.record(True, 3).seconds == 6


@pytest.mark.parametrize("platform", ["linux", "darwin", "win32"])
def test_clock_selection_and_expiry(monkeypatch, platform):
    elapsed = 0
    # Only the selected clock advances. Simulate 41 minutes of elapsed time.
    source = SimpleNamespace(monotonic=lambda: elapsed if platform == "win32" else 0)
    if platform != "win32":
        source.CLOCK_MONOTONIC = 1
        if platform == "linux":
            source.CLOCK_BOOTTIME = 2
        source.clock_gettime = lambda clock: elapsed if clock == (2 if platform == "linux" else 1) else 0
    monkeypatch.setattr(system_clock, "time", source)
    monkeypatch.setattr(system_clock, "sys", SimpleNamespace(platform=platform))
    cache.put("octo/hello", {"stars": 1})
    cooldown.record(False, 2400)
    elapsed = 2460
    assert cache.get("octo/hello") is None
    assert cooldown.active() is None


def test_overlapping_failures_never_shorten_wait_or_lose_later_streak(monkeypatch):
    clock = 0
    monkeypatch.setattr(cooldown, "now", lambda: clock)
    earlier = cooldown.generation()
    cooldown.record(True, 3)
    assert cooldown.record(True, None).seconds == 60
    assert cooldown.record(True, 4).seconds == 60
    clock = 60
    cooldown.succeeded(earlier)
    assert cooldown.record(True, 3).seconds == 120
    clock += 120
    assert cooldown.record(True, 1800).seconds == 1800
    clock += 1800 + cooldown.MAX_BACKOFF
    assert cooldown.record(True, 5).seconds == 5


def test_throttle_stops_an_already_running_lookup_before_next_call(monkeypatch):
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        cooldown.record(False, 30)
        return fake_github(request)

    use_fake_github(monkeypatch, upstream)
    response = client.get("/api/repo/octo/hello")
    assert response.status_code == 503
    assert response.json()["code"] == "primary_rate_limit"
    assert calls == ["/repos/octo/hello"]
