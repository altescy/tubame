"""Lazy descriptions of model-owned asynchronous sources."""

import asyncio
import math
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar, runtime_checkable

__all__ = ["Subscription", "every", "stream"]
M_co = TypeVar("M_co", covariant=True)


@runtime_checkable
class _Closable(Protocol):
    def aclose(self) -> Awaitable[None]: ...


@dataclass(frozen=True, slots=True)
class Subscription(Generic[M_co]):  # noqa: UP046
    """One source per (path, key). Change revision to replace captured parameters."""

    key: str
    revision: object
    _run: Callable[[Callable[[M_co], Awaitable[None]], Callable[[], None]], Awaitable[None]]

    path: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.key:
            raise ValueError("empty subscription key")

    def scope(self, name: str) -> "Subscription[M_co]":
        """Prefix the source identity without changing its revision or starting it."""
        if not name:
            raise ValueError("empty subscription scope")
        return Subscription(self.key, self.revision, self._run, (name, *self.path))

    def map[N](self, lift: Callable[[M_co], N]) -> "Subscription[N]":
        """Transform each event without starting or changing the source identity."""

        async def run(send: Callable[[N], Awaitable[None]], closing: Callable[[], None]) -> None:
            await self._run(lambda value: send(lift(value)), closing)

        return Subscription(self.key, self.revision, run, self.path)

    async def run(self, send: Callable[[M_co], Awaitable[None]]) -> None:
        """Run once under the caller's cancellation scope, awaiting every delivery."""
        await self._run(send, lambda: None)


def index_sources[M](sources: Iterable[Subscription[M]]) -> dict[tuple[tuple[str, ...], str], Subscription[M]]:
    """Validate the desired addresses before replacing any active sources."""
    desired: dict[tuple[tuple[str, ...], str], Subscription[M]] = {}
    for source in sources:
        address = (source.path, source.key)
        if address in desired:
            raise ValueError(f"duplicate subscription key: {address!r}")
        desired[address] = source
    return desired


async def run_source[M](
    source: Subscription[M], send: Callable[[M], Awaitable[None]], closing: Callable[[], None]
) -> None:
    """Notify the runtime before explicit close, in the original task context."""
    await source._run(send, closing)  # pyright: ignore[reportPrivateUsage] -- internal runtime adapter


def stream[M](key: str, start: Callable[[], AsyncIterator[M]], *, revision: object = None) -> Subscription[M]:
    """Start a fresh iterator. Close it on exhaustion, failure or cancellation."""

    async def run(send: Callable[[M], Awaitable[None]], closing: Callable[[], None]) -> None:
        source = start()
        try:
            async for value in source:
                await send(value)
        finally:
            if isinstance(source, _Closable):
                closing()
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

    async def run(send: Callable[[M], Awaitable[None]], closing: Callable[[], None]) -> None:
        while True:
            await sleep(seconds)
            await send(message)

    return Subscription(key, ("every", seconds, revision), run)
