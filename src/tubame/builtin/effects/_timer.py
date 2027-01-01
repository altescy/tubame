"""Timers composed with the public asynchronous stream factory."""

import asyncio
import math
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

from tubame.core import Subscription, stream


@dataclass(frozen=True)
class _TimerRevision:
    seconds: float
    revision: object


def every[M](
    key: str,
    seconds: float,
    message: M,
    *,
    revision: object = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> Subscription[M]:
    """Wait a positive delay in seconds before each delivery. No catch-up bursts."""
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("expected a finite positive interval")

    async def ticks() -> AsyncIterator[M]:
        while True:
            await sleep(seconds)
            yield message

    return stream(key, ticks, revision=_TimerRevision(seconds, revision))
