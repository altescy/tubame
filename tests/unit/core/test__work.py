import asyncio
from collections.abc import AsyncIterator

import pytest

from tubame.core import batch, cancel, cancel_scope, stream, task
from tubame.core._work import Delivery, Work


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
    async def values() -> AsyncIterator[int]:
        yield 1

    async def scenario() -> None:
        async with asyncio.TaskGroup() as group:
            work = Work[int](group, lambda _: None)
            with pytest.raises(ValueError, match="duplicate"):
                work.reconcile((stream("x", values), stream("x", values)))
            assert not work.running

    asyncio.run(scenario())


def test_subtree_cancels_pending_results_before_reuse() -> None:
    async def value() -> int:
        return 1

    async def scenario() -> None:
        queue: asyncio.Queue[Delivery[int]] = asyncio.Queue()
        async with asyncio.TaskGroup() as group:
            work = Work[int](group, queue.put_nowait)
            named = task(value, key="load")
            anon = task(value)
            jobs = batch(named, anon, anon, named.scope("b")).scope("a").map(lambda _: 0)
            work.schedule(batch(jobs, named.scope("a/b"), named.scope("ab"), named))
            old = [await queue.get() for _ in range(7)]
            work.schedule(batch(cancel_scope("a"), jobs))
            fresh = [await queue.get() for _ in range(4)]
            assert [event.value for event in old if work.accept(event)] == [1, 1, 1]
            assert all(work.accept(event) for event in fresh)
            assert not work.jobs

    asyncio.run(scenario())


def test_cancellation_resistant_child_and_other_owner() -> None:
    async def scenario() -> None:
        queue: asyncio.Queue[Delivery[int]] = asyncio.Queue()
        running = asyncio.Event()

        async def slow() -> int:
            running.set()
            try:
                await asyncio.Future[None]()
            except asyncio.CancelledError:
                return 1
            raise AssertionError

        async def fresh() -> int:
            return 2

        async with asyncio.TaskGroup() as group:
            work = Work[int](group, queue.put_nowait)
            work.schedule(task(slow).scope("pane").scope("root"))
            await running.wait()
            work.schedule(batch(cancel_scope("pane"), task(fresh).scope("pane")).scope("root"))
        done = queue.get_nowait()
        assert work.accept(done) and done.value == 2
        assert queue.empty() and not work.jobs

    asyncio.run(scenario())


def test_scoped_sources_reorder_retain_and_reopen() -> None:
    async def scenario() -> None:
        queue: asyncio.Queue[Delivery[str]] = asyncio.Queue()
        starts: list[int] = []

        async def values() -> AsyncIterator[int]:
            starts.append(1)
            yield 1

        async with asyncio.TaskGroup() as group:
            work = Work[str](group, queue.put_nowait)
            source = stream("load", values)
            a = source.scope("a").map(lambda _: "a")
            b = source.map(lambda _: "b").scope("b")
            work.reconcile((a, b))
            pending = [await queue.get(), await queue.get()]
            work.reconcile((b, a))
            with pytest.raises(ValueError, match="duplicate"):
                work.reconcile((a, a))
            work.schedule(cancel_scope("b"))
            work.reconcile((b,))
            work.reconcile((a, b))
            assert [event.value for event in pending if work.accept(event)] == ["b"]
            fresh = await queue.get()
            assert work.accept(fresh) and fresh.value == "a"
            assert len(starts) == 3

    asyncio.run(scenario())
