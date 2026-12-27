"""Exercise shared rate limits with a deterministic monotonic clock."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app import cache, cooldown
from app import clock as system_clock
from app.main import app
from tests.test_repo_api import fake_github, use_fake_github

client = TestClient(app)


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
        assert len(calls) == 4 + attempt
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
