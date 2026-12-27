"""Process-local cache for summaries and maintenance sections (ADRs 0002 and 0015)."""

from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future
from threading import Lock

from app.clock import elapsed

TTL_SECONDS = 300
CLEANUP_LIMIT = 8

_store: OrderedDict[str, tuple[float, dict]] = OrderedDict()
_inflight: dict[str, Future[dict]] = {}
_lock = Lock()


def _prune(now: float) -> None:
    # All entries have the same lifetime. The oldest fresh one ends the scan.
    for _ in range(CLEANUP_LIMIT):
        if not _store or now - next(iter(_store.values()))[0] <= TTL_SECONDS:
            break
        _store.popitem(last=False)


def _get(key: str, now: float) -> dict | None:
    _prune(now)
    entry = _store.get(key)
    if entry is None:
        return None
    stored_at, value = entry
    # The requested key may be past the cleanup budget.
    if now - stored_at > TTL_SECONDS:
        del _store[key]
        return None
    return value


def _put(key: str, value: dict, now: float) -> None:
    _prune(now)
    _store[key] = (now, value)
    _store.move_to_end(key)


def get(key: str, now: float | None = None) -> dict | None:
    with _lock:
        return _get(key, elapsed() if now is None else now)


def put(key: str, value: dict, now: float | None = None) -> None:
    with _lock:
        _put(key, value, elapsed() if now is None else now)


def get_or_load(
    key: str, load: Callable[[], dict], *, cacheable: Callable[[dict], bool] | None = None,
) -> dict:
    """Share one outcome among overlapping callers, even when it should not be stored."""
    with _lock:
        cached = _get(key, elapsed())
        if cached is not None:
            return cached
        pending = _inflight.get(key)
        leader = pending is None
        if leader:
            pending = Future()
            _inflight[key] = pending

    if not leader:
        return pending.result()

    try:
        value = load()
        store = cacheable is None or cacheable(value)
        with _lock:
            # A clear can detach this lookup while it is fetching.
            if _inflight.get(key) is pending:
                if store:
                    _put(key, value, elapsed())
                del _inflight[key]
    except BaseException as error:
        # Wake waiters even when the loader aborts or storing the result fails.
        with _lock:
            if _inflight.get(key) is pending:
                del _inflight[key]
        pending.set_exception(error)
        raise
    pending.set_result(value)
    return value


def clear() -> None:
    with _lock:
        _store.clear()
        _inflight.clear()
