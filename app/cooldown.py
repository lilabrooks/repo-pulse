"""Process-local GitHub retry policy. Never retain a request or a credential."""

from dataclasses import dataclass
from heapq import heappop, heappush
from math import ceil
from threading import Lock

from app.clock import elapsed as now

MAX_BACKOFF = 15 * 60
MAX_RETRIES = 3
SERVICE_CLEANUP_LIMIT = 8


@dataclass(frozen=True)
class Wait:
    secondary: bool
    seconds: int | None
    attempts: int = 0

    @property
    def stop(self) -> bool:
        return self.attempts > MAX_RETRIES


@dataclass
class _Deadline:
    # A verified rename shares this object only for the duration of a wait.
    until: float


_lock = Lock()
_until = 0.0
_limit = Wait(False, None)
_generation = 0
_service_until: dict[str, _Deadline] = {}
_expiries: list[tuple[float, str]] = []


def _expire_service_waits(at: float) -> None:
    # Keep one heap entry per name. A concurrent 5xx under either name may
    # have moved the shared deadline since the expiry was queued.
    for _ in range(SERVICE_CLEANUP_LIMIT):
        if not _expiries or _expiries[0][0] > at:
            break
        _, key = heappop(_expiries)
        until = _service_until[key].until
        if until <= at:
            del _service_until[key]
        else:
            heappush(_expiries, (until, key))


def service_wait(
    operation: str, *, canonical: str | None = None, retry_after: int | None = None,
) -> int | None:
    """Share exact deadlines with a verified public name. Round only for display."""
    keys = (operation, canonical) if canonical and canonical != operation else (operation,)
    with _lock:
        at = now()
        _expire_service_waits(at)
        # Ignore expired records even beyond the cleanup budget. Never
        # revive an old association when a repository name is reused.
        until = at + (retry_after or 0)
        deadline = None
        for key in keys:
            current = _service_until.get(key)
            if current and current.until > at:
                until = max(until, current.until)
                deadline = current
        if until <= at:
            return None
        if deadline is None:
            deadline = _Deadline(until)
        else:
            deadline.until = until
        for key in keys:
            if key not in _service_until:
                heappush(_expiries, (until, key))
            _service_until[key] = deadline
        return ceil(until - at)


def _remaining(at: float) -> Wait | None:
    if _until <= at:
        return None
    return Wait(_limit.secondary, ceil(_until - at), _limit.attempts)


def active() -> Wait | None:
    with _lock:
        return _remaining(now())


def record(secondary: bool, seconds: int | None) -> Wait:
    """Only fresh GitHub failures count. Concurrent responses share an attempt."""
    global _limit, _until, _generation
    with _lock:
        at = now()
        _generation += 1
        if secondary and seconds is None:
            seconds = 60
        current = _remaining(at)
        # Only round the wait for display. Equal rounded delays can end at
        # different instants if two responses arrive within the same second.
        if current and _until >= at + (seconds or 0):
            return current
        attempts = 0
        if secondary:
            attempts = 1
            if _limit.secondary and at < _until + MAX_BACKOFF:
                attempts = _limit.attempts
                if not current:
                    attempts += 1
                    seconds = max(seconds, min(MAX_BACKOFF, 2 * _limit.seconds))
        _until = at + (seconds or 0)
        _limit = Wait(secondary, seconds, attempts)
        return _limit


def generation() -> int:
    with _lock:
        return _generation


def succeeded(started: int) -> None:
    """Only a fresh operation started after the latest limit can end a streak."""
    global _limit
    with _lock:
        if started == _generation and not _remaining(now()):
            _limit = Wait(False, None)


def clear() -> None:
    """Simulate a process restart in offline tests."""
    global _limit, _until, _generation
    with _lock:
        _limit = Wait(False, None)
        _until = 0.0
        _generation += 1
        _service_until.clear()
        _expiries.clear()
