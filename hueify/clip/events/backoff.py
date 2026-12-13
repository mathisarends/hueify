import math
import random
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ReconnectPolicy:
    """Timing rules the event stream follows while recovering a lost connection."""

    initial_backoff: float = 1.0
    max_backoff: float = 30.0
    backoff_factor: float = 2.0

    # A connection that held this long did work, so the next failure is treated
    # as a new incident rather than a continuation of the previous one.
    healthy_after: float = 30.0

    connect_timeout_seconds: float = 10.0

    # The bridge stays silent while nothing changes, so this is not a health
    # signal - it is the upper bound on how long a dead socket can look alive.
    # A stream that stays quiet this long is reopened at once, without backoff.
    read_timeout_seconds: float = 90.0

    # Consecutive reconnect attempts after the initial connection attempt.
    # Reopening a quiet stream is not a failure and does not count.
    max_retries: int | None = None

    def __post_init__(self) -> None:
        positive = {
            "initial_backoff": self.initial_backoff,
            "max_backoff": self.max_backoff,
            "connect_timeout_seconds": self.connect_timeout_seconds,
            "read_timeout_seconds": self.read_timeout_seconds,
        }
        for name, value in positive.items():
            if not (math.isfinite(value) and value > 0):
                raise ValueError(f"{name} must be a positive number of seconds")
        if not (math.isfinite(self.backoff_factor) and self.backoff_factor >= 1):
            raise ValueError("backoff_factor must be a number of at least 1")
        if not (math.isfinite(self.healthy_after) and self.healthy_after >= 0):
            raise ValueError("healthy_after must be a non-negative number of seconds")
        limit = self.max_retries
        if limit is not None and (type(limit) is not int or limit < 0):
            raise ValueError("max_retries must be a non-negative integer or None")


class Backoff:
    """Exponentially growing delays, jittered so parallel clients do not sync up."""

    def __init__(self, policy: ReconnectPolicy) -> None:
        self._policy = policy
        self._ceiling = min(policy.initial_backoff, policy.max_backoff)

    def reset(self) -> None:
        self._ceiling = min(self._policy.initial_backoff, self._policy.max_backoff)

    def next_delay(self) -> float:
        ceiling = self._ceiling
        self._ceiling = min(
            ceiling * self._policy.backoff_factor, self._policy.max_backoff
        )
        return ceiling / 2 + random.uniform(0, ceiling / 2)
