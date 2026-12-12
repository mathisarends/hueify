from datetime import timedelta

import pytest

from hueify.duration import Duration, to_milliseconds


@pytest.mark.parametrize(
    ("duration", "milliseconds"),
    [(0, 0), (2, 2000), (0.0004, 0), (1.5, 1500), (timedelta(minutes=1), 60_000)],
)
def test_seconds_become_whole_milliseconds(
    duration: Duration, milliseconds: int
) -> None:
    assert to_milliseconds(duration) == milliseconds


@pytest.mark.parametrize(
    "duration", [-1, float("nan"), float("inf"), timedelta(seconds=-1)]
)
def test_an_impossible_duration_is_refused(duration: Duration) -> None:
    with pytest.raises(ValueError, match="finite and cannot be negative"):
        to_milliseconds(duration)
