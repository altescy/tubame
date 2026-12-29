import asyncio
from collections.abc import AsyncIterator
from typing import assert_type

import pytest

from tubame import Subscription, every, stream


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


@pytest.mark.parametrize("delay", [0, -1, float("inf"), float("nan")])
def test_invalid_timer(delay: float) -> None:
    with pytest.raises(ValueError):
        every("t", delay, None)
    with pytest.raises(ValueError):
        every("", 1, None)


def test_virtual_time() -> None:
    now = 0.0
    ticks: list[float] = []

    async def advance(seconds: float) -> None:
        nonlocal now
        now += seconds

    async def receive(msg: None) -> None:
        nonlocal now
        ticks.append(now)
        if len(ticks) == 3:
            raise asyncio.CancelledError
        now += 5

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(every("tick", 0.25, None, sleep=advance).run(receive))
    assert ticks == [0.25, 5.5, 10.75]


def test_source_scope() -> None:
    item = every("tick", 1, 1)
    scoped = item.scope("b").map(str).scope("a")
    assert_type(scoped, Subscription[str])
    assert item.path == () and scoped.path == ("a", "b")
    assert scoped.key == item.key and scoped.revision == item.revision
    with pytest.raises(ValueError):
        item.scope("")
