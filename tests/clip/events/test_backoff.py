import random
from unittest.mock import patch

import pytest

from hueify import ReconnectPolicy
from hueify.clip.events.backoff import Backoff


def make_backoff(**overrides: float) -> Backoff:
    policy = ReconnectPolicy(
        initial_backoff=1.0,
        max_backoff=8.0,
        backoff_factor=2.0,
        **overrides,
    )
    return Backoff(policy)


class TestBackoff:
    def test_delays_grow_exponentially(self) -> None:
        backoff = make_backoff()

        with patch.object(random, "uniform", side_effect=lambda low, high: high):
            delays = [backoff.next_delay() for _ in range(5)]

        assert delays == [1.0, 2.0, 4.0, 8.0, 8.0]

    def test_delays_never_exceed_the_ceiling(self) -> None:
        backoff = make_backoff()

        delays = [backoff.next_delay() for _ in range(10)]

        assert max(delays) <= 8.0

    def test_delays_are_never_zero(self) -> None:
        backoff = make_backoff()

        delays = [backoff.next_delay() for _ in range(10)]

        assert min(delays) >= 0.5

    def test_delays_are_jittered(self) -> None:
        with patch.object(random, "uniform", side_effect=[0.0, 0.25, 0.5]) as jitter:
            delays = [make_backoff().next_delay() for _ in range(3)]

        assert delays == [0.5, 0.75, 1.0]
        jitter.assert_called_with(0, 0.5)

    def test_reset_starts_over_at_the_shortest_delay(self) -> None:
        backoff = make_backoff()
        for _ in range(5):
            backoff.next_delay()

        backoff.reset()

        assert backoff.next_delay() <= 1.0

    def test_delays_never_overflow_after_many_failed_attempts(self) -> None:
        # Regression: with backoff_factor=2.0, the attempt counter used to keep
        # growing past the point the ceiling saturated, and around attempt 1024
        # `backoff_factor**attempt` overflowed a float - crashing a supervisor
        # that never gets a healthy connection to reset against (e.g. the
        # bridge being unreachable for hours).
        backoff = make_backoff()

        delays = [backoff.next_delay() for _ in range(5000)]

        assert max(delays) <= 8.0

    def test_a_tiny_first_delay_climbs_to_the_ceiling(self) -> None:
        policy = ReconnectPolicy(initial_backoff=5e-324, max_backoff=8.0)
        backoff = Backoff(policy)

        delays = [backoff.next_delay() for _ in range(5000)]

        assert 4.0 <= delays[-1] <= 8.0


class TestReconnectPolicy:
    @pytest.mark.parametrize("value", [0.0, -1.0, float("inf"), float("nan")])
    @pytest.mark.parametrize(
        "name",
        [
            "initial_backoff",
            "max_backoff",
            "connect_timeout_seconds",
            "read_timeout_seconds",
        ],
    )
    def test_refuses_delays_that_cannot_pace_a_reconnect(
        self, name: str, value: float
    ) -> None:
        with pytest.raises(ValueError, match=f"{name} must be a positive number"):
            ReconnectPolicy(**{name: value})

    @pytest.mark.parametrize(
        ("name", "value"),
        [
            ("backoff_factor", 0.5),
            ("healthy_after", -1.0),
            ("healthy_after", float("nan")),
        ],
    )
    def test_refuses_a_shrinking_backoff_and_a_negative_uptime(
        self, name: str, value: float
    ) -> None:
        with pytest.raises(ValueError, match=name):
            ReconnectPolicy(**{name: value})

    def test_accepts_the_shortest_useful_settings(self) -> None:
        policy = ReconnectPolicy(
            initial_backoff=0.001, backoff_factor=1, healthy_after=0, max_retries=0
        )

        assert policy.initial_backoff == 0.001
