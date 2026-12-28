import asyncio
from collections.abc import AsyncIterator

import pytest

from tubame import batch, cancel, every, stream, task
from tubame._work import Delivery, Work


def test_stale_queue_and_pressure() -> None:
    async def scenario() -> None:
        queue: asyncio.Queue[Delivery[int]] = asyncio.Queue()
        produced: list[int] = []
        closed: list[int] = []

        async def items() -> AsyncIterator[int]:
            try:
                for i in range(10000):
                    produced.append(i)
                    yield i
            finally:
                closed.append(1)

        async with asyncio.TaskGroup() as group:
            work = Work[int](group, queue.put_nowait)
            source = stream("s", items)
            work.reconcile((source,))
            old = await queue.get()
            assert produced == [0]
            work.reconcile(())
            work.reconcile((source,))
            assert not work.accept(old)
            first = await queue.get()
            assert work.accept(first)
            second = await queue.get()
            assert second.value == 1 and produced == [0, 0, 1]
            work.close()
        assert closed == [1, 1]

    asyncio.run(scenario())


def test_command_replacement_and_cancel() -> None:
    async def scenario() -> None:
        queue: asyncio.Queue[Delivery[str]] = asyncio.Queue()

        async def fetch() -> str:
            return "ok"

        async with asyncio.TaskGroup() as group:
            work = Work[str](group, queue.put_nowait)
            cmd = task(fetch, key="load")
            work.schedule(cmd)
            first = await queue.get()
            work.schedule(cmd.map(str.upper))
            second = await queue.get()
            assert not work.accept(first)
            assert work.accept(second) and second.value == "OK"
            work.schedule(cmd)
            stale = await queue.get()
            work.schedule(batch(cancel("load"), cancel("missing")))
            assert not work.accept(stale)
            work.close()

    asyncio.run(scenario())


def test_invalid_plan() -> None:
    async def scenario() -> None:
        async with asyncio.TaskGroup() as group:
            work = Work[int](group, lambda _: None)
            with pytest.raises(ValueError, match="duplicate"):
                work.reconcile((every("x", 1, 1), every("x", 2, 2)))
            assert not work.running

    asyncio.run(scenario())
