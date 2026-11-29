from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

type HandshakePhase = Literal["cookie", "server_hello", "server_finished"]


@dataclass(frozen=True, slots=True, kw_only=True)
class RetryEvent:
    """An upcoming retry. Attempts start at one and delay is in seconds."""

    source: Literal["sse", "entertainment"]
    attempt: int
    max_retries: int | None
    delay: float
    phase: HandshakePhase | None = None
    area_id: UUID | None = None


type RetryHandler = Callable[[RetryEvent], None]
