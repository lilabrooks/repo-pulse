"""Process-local GitHub retry policy. Never retain a request or a credential."""

from dataclasses import dataclass
from math import ceil
from threading import Lock

from app.clock import elapsed as now

MAX_BACKOFF = 15 * 60
MAX_RETRIES = 3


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
