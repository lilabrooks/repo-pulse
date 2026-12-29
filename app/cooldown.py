"""Process-local GitHub retry policy. Never retain a request or a credential."""

from dataclasses import dataclass
from heapq import heappop, heappush
from threading import Lock

from app.clock import elapsed as now

SECONDARY_FALLBACK = 60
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


@dataclass(frozen=True)
class _Backoff:
    attempts: int = 0
    seconds: int = 0


_lock = Lock()
_until = 0.0
_secondary = _Backoff()
_prior_secondary = _Backoff()
_generation = 0
_service_until: dict[str, _Deadline] = {}
_expiries: list[tuple[float, str]] = []


def _seconds_left(until: float, at: float) -> int:
    """Round an active wait up only when a fractional second remains."""
    # Subtraction can turn a whole delay into e.g. 600.0000000000001.
    # Compare against the original deadline using the same clock arithmetic.
    whole = int(until - at)
    return whole + 1 if at + whole < until else whole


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
        return _seconds_left(until, at)


def _remaining(at: float) -> Wait | None:
    if _until <= at:
        return None
    return Wait(_secondary.attempts > 0, _seconds_left(_until, at), _secondary.attempts)


def active() -> Wait | None:
    with _lock:
        return _remaining(now())


def record(secondary: bool, seconds: int | None, *, reset_seconds: int = 0) -> Wait:
    """Only fresh GitHub failures count. Concurrent responses share an attempt."""
    global _secondary, _prior_secondary, _until, _generation
    with _lock:
        at = now()
        _generation += 1
        if at >= _until:
            # A primary response can arrive first. Keep the preceding streak
            # available in case a concurrent secondary response follows it.
            _prior_secondary = _secondary if at < _until + MAX_BACKOFF else _Backoff()
            _secondary = _Backoff()
        if secondary:
            seconds = seconds or SECONDARY_FALLBACK
            if not _secondary.attempts:
                seconds = max(seconds, min(MAX_BACKOFF, 2 * _prior_secondary.seconds))
            _secondary = _Backoff(_prior_secondary.attempts + 1, max(seconds, _secondary.seconds))
        # Only the deadline is shared. A primary delay must neither erase
        # secondary guidance nor feed the next secondary backoff calculation.
        _until = max(_until, at + max(seconds or 0, reset_seconds))
        return _remaining(at) or Wait(False, None)


def generation() -> int:
    with _lock:
        return _generation


def succeeded(started: int) -> None:
    """Only a fresh operation started after the latest limit can end a streak."""
    global _secondary, _prior_secondary
    with _lock:
        if started == _generation and not _remaining(now()):
            _secondary = _prior_secondary = _Backoff()


def clear() -> None:
    """Simulate a process restart in offline tests."""
    global _secondary, _prior_secondary, _until, _generation
    with _lock:
        _secondary = _prior_secondary = _Backoff()
        _until = 0.0
        _generation += 1
        _service_until.clear()
        _expiries.clear()
