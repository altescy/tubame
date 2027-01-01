import asyncio
from collections.abc import AsyncIterator
from typing import assert_type

import pytest

from tubame.builtin.effects import every
from tubame.core import Subscription, stream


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


def test_timer_identity_distinguishes_intervals_revisions_and_plain_streams() -> None:
    async def values() -> AsyncIterator[str]:
        yield "tick"

    timer = every("tick", 1, "first", revision="same")
    assert timer.revision == every("tick", 1, "second", revision="same").revision
    assert timer.revision != every("tick", 2, "first", revision="same").revision
    assert timer.revision != every("tick", 1, "first", revision="new").revision
    assert timer.revision != stream("tick", values, revision="same").revision
