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
    delay_seconds: float
    phase: HandshakePhase | None = None
    area_id: UUID | None = None

    def __str__(self) -> str:
        source = "SSE" if self.source == "sse" else "Entertainment"
        limit = "" if self.max_retries is None else f"/{self.max_retries}"
        when = "now" if self.delay_seconds == 0 else f"in {self.delay_seconds:.1f}s"
        phase = f" ({self.phase})" if self.phase is not None else ""
        return f"{source}: retrying {self.attempt}{limit} {when}{phase}"
