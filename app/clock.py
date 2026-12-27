"""Elapsed time for in-memory deadlines, including sleep where supported."""

import sys
import time


def elapsed() -> float:
    if hasattr(time, "CLOCK_BOOTTIME"):
        return time.clock_gettime(time.CLOCK_BOOTTIME)
    if sys.platform == "darwin":
        # Darwin's CLOCK_MONOTONIC includes sleep, unlike mach_absolute_time.
        return time.clock_gettime(time.CLOCK_MONOTONIC)
    return time.monotonic()
