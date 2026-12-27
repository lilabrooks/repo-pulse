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


_lock = Lock()
_until = 0.0
_limit = Wait(False, None)
_generation = 0
_service_until: dict[str, float] = {}
_expiries: list[tuple[float, str]] = []


def service_wait(operation: str, *, retry_after: int | None = None) -> int | None:
    """Read one operation's wait. Only a fresh 5xx can extend its deadline."""
    with _lock:
        at = now()
        # Deadlines can expire out of order. A later response can supersede a
        # queued deadline for the same operation, so never delete its replacement.
        for _ in range(SERVICE_CLEANUP_LIMIT):
            if not _expiries or _expiries[0][0] > at:
                break
            expired, key = heappop(_expiries)
            if _service_until.get(key) == expired:
                del _service_until[key]
        # Check the requested key directly even if it is beyond the cleanup limit.
        until = _service_until.get(operation, at)
        if retry_after is not None and retry_after > 0 and at + retry_after > until:
            until = at + retry_after
            _service_until[operation] = until
            heappush(_expiries, (until, operation))
        return ceil(until - at) if until > at else None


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
