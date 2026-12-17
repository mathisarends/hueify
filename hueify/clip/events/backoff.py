import math
import random
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ReconnectPolicy:
    initial_backoff: float = 1.0
    max_backoff: float = 30.0
    backoff_factor: float = 2.0

    healthy_after: float = 30.0

    connect_timeout_seconds: float = 10.0

    read_timeout_seconds: float = 90.0

    max_retries: int | None = None

    def __post_init__(self) -> None:
        _require_positive_seconds(
            initial_backoff=self.initial_backoff,
            max_backoff=self.max_backoff,
            connect_timeout_seconds=self.connect_timeout_seconds,
            read_timeout_seconds=self.read_timeout_seconds,
        )
        _require_backoff_factor(self.backoff_factor)
        _require_healthy_after(self.healthy_after)
        _require_retry_limit(self.max_retries)


class Backoff:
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


def _require_positive_seconds(**durations: float) -> None:
    for name, value in durations.items():
        if not (math.isfinite(value) and value > 0):
            raise ValueError(f"{name} must be a positive number of seconds")


def _require_backoff_factor(factor: float) -> None:
    if not (math.isfinite(factor) and factor >= 1):
        raise ValueError("backoff_factor must be a number of at least 1")


def _require_healthy_after(seconds: float) -> None:
    if not (math.isfinite(seconds) and seconds >= 0):
        raise ValueError("healthy_after must be a non-negative number of seconds")


def _require_retry_limit(limit: int | None) -> None:
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("max_retries must be a non-negative integer or None")
