"""Durations in seconds, converted to the milliseconds of the bridge."""

from datetime import timedelta
from math import isfinite

type Duration = float | timedelta


def to_milliseconds(duration: Duration) -> int:
    seconds = duration.total_seconds() if isinstance(duration, timedelta) else duration
    if not isfinite(seconds) or seconds < 0:
        raise ValueError("A duration must be finite and cannot be negative")
    return round(seconds * 1000)
