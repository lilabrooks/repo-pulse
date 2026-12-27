"""Process-local TTL cache for repo summaries (ADR 0002)."""

from threading import Lock

from app.clock import elapsed

TTL_SECONDS = 300

_store: dict[str, tuple[float, dict]] = {}
_lock = Lock()


def get(key: str, now: float | None = None) -> dict | None:
    # An expired read must not delete a concurrent replacement.
    with _lock:
        entry = _store.get(key)
        if entry is None:
            return None
        stored_at, value = entry
        now = elapsed() if now is None else now
        if now - stored_at > TTL_SECONDS:
            del _store[key]
            return None
        return value


def put(key: str, value: dict, now: float | None = None) -> None:
    with _lock:
        _store[key] = (elapsed() if now is None else now, value)


def clear() -> None:
    with _lock:
        _store.clear()
