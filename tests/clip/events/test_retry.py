import pytest

from hueify import RetryEvent


@pytest.mark.parametrize(
    ("event", "text"),
    [
        (
            RetryEvent(source="sse", attempt=1, max_retries=3, delay_seconds=4.2),
            "SSE: retrying 1/3 in 4.2s",
        ),
        (
            RetryEvent(source="sse", attempt=4, max_retries=None, delay_seconds=12.34),
            "SSE: retrying 4 in 12.3s",
        ),
        (
            RetryEvent(
                source="entertainment",
                attempt=2,
                max_retries=3,
                delay_seconds=0,
                phase="server_hello",
            ),
            "Entertainment: retrying 2/3 now (server_hello)",
        ),
    ],
)
def test_a_retry_reads_well_in_a_log(event: RetryEvent, text: str) -> None:
    assert str(event) == text
