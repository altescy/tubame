"""Lazy descriptions of model-owned asynchronous sources."""

import asyncio
import math
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar, runtime_checkable

__all__ = ["Subscription", "every", "stream"]
M_co = TypeVar("M_co", covariant=True)


@runtime_checkable
class _Closable(Protocol):
    def aclose(self) -> Awaitable[None]: ...


@dataclass(frozen=True, slots=True)
class Subscription(Generic[M_co]):  # noqa: UP046
    """One source per key. Change revision to replace captured parameters."""

    key: str
    revision: object
    _run: Callable[[Callable[[M_co], Awaitable[None]]], Awaitable[None]]

    def __post_init__(self) -> None:
        if not self.key:
            raise ValueError("empty subscription key")

    def map[N](self, lift: Callable[[M_co], N]) -> "Subscription[N]":
        """Transform each event without starting or changing the source identity."""

        async def run(send: Callable[[N], Awaitable[None]]) -> None:
            await self._run(lambda value: send(lift(value)))

        return Subscription(self.key, self.revision, run)

    async def run(self, send: Callable[[M_co], Awaitable[None]]) -> None:
        """Run once under the caller's cancellation scope, awaiting every delivery."""
        await self._run(send)


def stream[M](key: str, start: Callable[[], AsyncIterator[M]], *, revision: object = None) -> Subscription[M]:
    """Start a fresh iterator. Close it on exhaustion, failure or cancellation."""

    async def run(send: Callable[[M], Awaitable[None]]) -> None:
        source = start()
        try:
            async for value in source:
                await send(value)
        finally:
            if isinstance(source, _Closable):
                await source.aclose()

    return Subscription(key, ("stream", revision), run)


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

    async def run(send: Callable[[M], Awaitable[None]]) -> None:
        while True:
            await sleep(seconds)
            await send(message)

    return Subscription(key, ("every", seconds, revision), run)
