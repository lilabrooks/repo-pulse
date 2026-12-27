"""Cache and token behavior per ADRs 0002 and 0015. GitHub stays fully mocked."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import httpx
import pytest
from fastapi.testclient import TestClient

from app import cache, github
from app.main import app
from tests.test_repo_api import fake_github

client = TestClient(app)


def test_cache_expires_after_ttl():
    cache.put("k", {"v": 1}, now=1000.0)
    assert cache.get("k", now=1000.0 + cache.TTL_SECONDS) == {"v": 1}
    assert cache.get("k", now=1001.0 + cache.TTL_SECONDS) is None


def test_lookup_expiry_is_relative_to_completion_and_hits_do_not_extend_it(monkeypatch):
    now = 0
    monkeypatch.setattr(cache, "elapsed", lambda: now)

    def load():
        nonlocal now
        now += 10
        return {"loaded_at": now}

    assert cache.get_or_load("k", load) == {"loaded_at": 10}
    now += cache.TTL_SECONDS
    assert cache.get_or_load("k", load) == {"loaded_at": 10}
    now += 1
    expected_completion = now + 10
    assert cache.get_or_load("k", load) == {"loaded_at": expected_completion}


def test_cleanup_bounds_work_but_never_serves_an_expired_key():
    limit = cache.CLEANUP_LIMIT
    old = [str(i) for i in range(2 * limit + 2)]
    cache.put("renewed", {"v": 1}, now=0)
    for key in old:
        cache.put(key, {"v": 1}, now=0)
    cache.put("renewed", {"v": 2}, now=cache.TTL_SECONDS)
    assert cache.get(old[0], now=cache.TTL_SECONDS) == {"v": 1}

    # Inspect retained keys directly because another read would run another batch.
    later = cache.TTL_SECONDS + 1
    cache.put("fresh", {"v": 3}, now=later)
    assert list(cache._store) == old[limit:] + ["renewed", "fresh"]
    assert cache.get(old[-1], now=later) is None
    assert list(cache._store) == [old[-2], "renewed", "fresh"]
    assert cache.get("renewed", now=later) == {"v": 2}
    assert list(cache._store) == ["renewed", "fresh"]


@pytest.mark.parametrize("fails, store", [(False, True), (True, True), (False, False)])
def test_overlapping_loads_share_one_outcome_without_blocking_other_keys(monkeypatch, fails, store):
    started, release = Event(), Event()
    joined = Barrier(3, timeout=5)

    def load():
        started.set()
        assert release.wait(10)
        if fails:
            raise RuntimeError("lookup failed")
        return {"v": 1}

    def unexpected_load():
        pytest.fail("duplicate load")

    with ThreadPoolExecutor(max_workers=4) as pool:
        leader = pool.submit(cache.get_or_load, "k", load, cacheable=lambda result: store)
        try:
            assert started.wait(5)
            # Hold the leader until both followers have joined this exact lookup.
            pending = cache._inflight["k"]
            result = pending.result

            def wait_for_result():
                joined.wait()
                return result(timeout=5)

            monkeypatch.setattr(pending, "result", wait_for_result)
            followers = [pool.submit(cache.get_or_load, "k", unexpected_load) for _ in range(2)]
            joined.wait()
            other = pool.submit(cache.get_or_load, "other", lambda: {"v": 2})
            assert other.result(timeout=5) == {"v": 2}
        finally:
            release.set()
        for caller in [leader, *followers]:
            if fails:
                with pytest.raises(RuntimeError, match="lookup failed"):
                    caller.result(timeout=5)
            else:
                assert caller.result(timeout=5) == {"v": 1}

    assert not cache._inflight
    if fails or not store:
        assert cache.get("k") is None
        assert cache.get_or_load("k", lambda: {"v": 1}) == {"v": 1}
    assert cache.get_or_load("k", unexpected_load) == {"v": 1}


def test_clear_detaches_old_load_without_overwriting_replacement():
    started, release = Event(), Event()

    def old_load():
        started.set()
        assert release.wait(10)
        return {"v": 1}

    with ThreadPoolExecutor(max_workers=2) as pool:
        old = pool.submit(cache.get_or_load, "k", old_load)
        try:
            assert started.wait(5)
            cache.clear()
            new = pool.submit(cache.get_or_load, "k", lambda: {"v": 2})
            assert new.result(timeout=5) == {"v": 2}
        finally:
            release.set()
        assert old.result(timeout=5) == {"v": 1}
    assert cache.get("k") == {"v": 2}
    assert not cache._inflight


def test_second_query_is_served_from_cache(monkeypatch):
    calls = []

    def counting_github(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return fake_github(request)

    transport = httpx.MockTransport(counting_github)
    monkeypatch.setattr(
        github, "make_client", lambda t=transport: httpx.Client(
            base_url=github.API_ROOT, transport=t
        )
    )

    first = client.get("/api/repo/octo/hello")
    calls_after_first = len(calls)
    second = client.get("/api/repo/octo/hello")

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert calls_after_first == 5  # repo, open PRs, release, commits, closed PRs
    assert len(calls) == calls_after_first  # cache hit: zero new upstream calls
    mixed_case = client.get("/api/repo/OCTO/Hello")
    assert mixed_case.json() == first.json()
    assert len(calls) == calls_after_first


def test_errors_are_not_cached(monkeypatch):
    transport = httpx.MockTransport(fake_github)
    monkeypatch.setattr(
        github, "make_client", lambda t=transport: httpx.Client(
            base_url=github.API_ROOT, transport=t
        )
    )
    assert client.get("/api/repo/octo/missing").status_code == 404
    assert client.get("/api/repo/octo/missing").status_code == 404


def test_token_attached_only_when_env_is_set(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert "authorization" not in github.make_client().headers

    monkeypatch.setenv("GITHUB_TOKEN", "t-123")
    assert github.make_client().headers["authorization"] == "Bearer t-123"
