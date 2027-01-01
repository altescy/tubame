import asyncio
from collections.abc import AsyncIterator
from typing import assert_type

from tubame.core import Subscription, stream


def test_laziness_mapping_and_reuse() -> None:
    log: list[str] = []

    async def values() -> AsyncIterator[int]:
        log.append("started")
        try:
            yield 1
            yield 2
        finally:
            log.append("closed")

    async def collect(item: str) -> None:
        log.append(item)

    source = stream("values", values).map(lambda n: n + 1).map(str)
    assert_type(source, Subscription[str])
    assert not log
    for _ in range(2):
        asyncio.run(source.run(collect))
    assert log == ["started", "2", "3", "closed"] * 2
