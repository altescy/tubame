import asyncio
from collections.abc import AsyncIterator
from contextlib import nullcontext

import pytest

from tubame.builtin.effects import every
from tubame.core import App, Done, Subscription, Text, Transition, batch, cancel, none, stream, task
from tubame.core._runtime import drive


async def run[M](app: App[int, M]) -> int:
    async with asyncio.timeout(2):
        return await drive(app, app.start(), lambda _: None, lambda _: nullcontext())


def test_start_retain_replace_and_exit() -> None:
    lifecycle: list[str] = []

    def sources(n: int) -> tuple[Subscription[int], ...]:
        revision = n // 2

        async def events() -> AsyncIterator[int]:
            lifecycle.append(f"start {revision}")
            try:
                yield revision * 2 + 1
                yield revision * 2 + 2
                pytest.fail("old source resumed")
            finally:
                lifecycle.append(f"stop {revision}")

        return (stream("events", events, revision=revision),)

    def update(n: int, msg: int) -> Transition[int, int]:
        assert msg == n + 1
        return Done(msg) if msg == 4 else (msg, none())

    app = App(initial=0, view=lambda _: Text("test"), update=update, subscriptions=sources)
    app.start()
    assert not lifecycle
    assert asyncio.run(run(app)) == 4
    assert sorted(lifecycle) == ["start 0", "start 1", "stop 0", "stop 1"]


def test_exhaustion_does_not_restart() -> None:
    starts: list[int] = []

    async def scenario() -> None:
        ended = asyncio.Event()

        async def once() -> AsyncIterator[str]:
            starts.append(1)
            yield "event"
            ended.set()

        async def finish() -> str:
            await ended.wait()
            return "finish"

        def update(n: int, msg: str) -> Transition[int, str]:
            if msg == "finish":
                return Done(n)
            return n + 1, task(finish)

        app = App(initial=0, view=lambda _: Text(""), update=update, subscriptions=lambda _: (stream("once", once),))
        assert await run(app) == 1

    asyncio.run(scenario())
    assert starts == [1]


def test_late_result_after_cancellation() -> None:
    async def scenario() -> None:
        started = asyncio.Event()
        cleaned = asyncio.Event()

        async def stubborn() -> str:
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cleaned.set()
            return "obsolete"

        async def stop() -> str:
            await started.wait()
            return "stop"

        async def finish() -> str:
            await cleaned.wait()
            return "finish"

        async def begin() -> AsyncIterator[str]:
            yield "begin"

        def update(n: int, msg: str) -> Transition[int, str]:
            if msg == "begin":
                return n, batch(task(stubborn, key="same"), task(stop))
            if msg == "stop":
                return n, batch(cancel("same"), task(finish))
            assert msg == "finish"
            return Done(1)

        app = App(initial=0, view=lambda _: Text(""), update=update, subscriptions=lambda _: (stream("same", begin),))
        assert await run(app) == 1

    asyncio.run(scenario())


def test_stream_failure_and_external_cancellation() -> None:
    async def scenario(fail: bool) -> None:
        started = asyncio.Event()
        cleaned = asyncio.Event()

        async def wait() -> AsyncIterator[str]:
            try:
                started.set()
                await asyncio.Event().wait()
                yield "unreachable"
            finally:
                cleaned.set()

        async def crash() -> AsyncIterator[str]:
            await started.wait()
            raise OSError("source failed")
            yield "never"

        def sources(_: int) -> tuple[Subscription[str], ...]:
            return (stream("waiting", wait), stream("error", crash) if fail else every("tick", 60, "tick"))

        app = App[int, str](initial=0, view=lambda _: Text(""), update=lambda n, _: Done(n), subscriptions=sources)
        driver = asyncio.create_task(run(app))
        await started.wait()
        if not fail:
            driver.cancel()
        with pytest.raises(OSError if fail else asyncio.CancelledError):
            await driver
        assert cleaned.is_set()

    for fail in (True, False):
        asyncio.run(scenario(fail))


def test_timer_reconfiguration_without_real_sleep() -> None:
    delays: list[float] = []

    async def advance(seconds: float) -> None:
        delays.append(seconds)

    def sources(n: int) -> tuple[Subscription[str], ...]:
        return (every("timer", 1 if n < 2 else 2, "tick", sleep=advance),)

    def update(n: int, msg: str) -> Transition[int, str]:
        assert msg == "tick"
        return Done(n + 1) if n == 3 else (n + 1, none())

    app = App(initial=0, view=lambda _: Text("time"), update=update, subscriptions=sources)
    assert asyncio.run(run(app)) == 4
    assert delays == [1, 1, 2, 2]


def test_failure_in_mapping_closes_generator() -> None:
    closed: list[str] = []

    async def source() -> AsyncIterator[int]:
        try:
            yield 42
        finally:
            closed.append("closed")

    def broken(_: int) -> str:
        raise ValueError("bad mapping")

    app = App[int, str](
        initial=0,
        view=lambda _: Text(""),
        update=lambda n, _: Done(n),
        subscriptions=lambda _: (stream("a", source).map(broken),),
    )
    with pytest.raises(ValueError, match="bad mapping"):
        asyncio.run(run(app))
    assert closed == ["closed"]


@pytest.mark.parametrize("case", ["exhausted", "failure", "external"])
def test_runtime_waits_for_started_cleanup(case: str) -> None:
    async def scenario() -> None:
        started = asyncio.Event()
        release = asyncio.Event()
        finished = asyncio.Event()

        async def close() -> None:
            started.set()
            await release.wait()
            finished.set()

        class Finite:
            def __aiter__(self) -> AsyncIterator[int]:
                return self

            async def __anext__(self) -> int:
                raise StopAsyncIteration

            async def aclose(self) -> None:
                await close()

        async def removed() -> AsyncIterator[int]:
            try:
                yield 1
            finally:
                await close()

        async def trigger() -> AsyncIterator[int]:
            await started.wait()
            if case == "failure":
                raise ValueError("sibling")
            yield 2

        def sources(n: int) -> tuple[Subscription[int], ...]:
            if case == "exhausted":
                return stream("finite", Finite), stream("trigger", trigger)
            return (
                (stream("remove", removed),) if not n else ((stream("trigger", trigger),) if case == "failure" else ())
            )

        app = App[int, int](
            initial=0,
            view=lambda _: Text("test"),
            subscriptions=sources,
            update=lambda _, m: Done(m) if m == 2 else (m, none()),
        )
        running = asyncio.create_task(run(app))
        await started.wait()
        if case == "external":
            running.cancel()
        # Allow the group to begin shutdown while cleanup is blocked.
        await asyncio.wait({running}, timeout=0.03)
        release.set()
        if case == "exhausted":
            assert await running == 2
        else:
            with pytest.raises(ValueError if case == "failure" else asyncio.CancelledError):
                await running
        assert finished.is_set()

    asyncio.run(asyncio.wait_for(scenario(), 3))


def test_stream_cleanup_keeps_the_producer_context() -> None:
    from contextvars import ContextVar

    active = ContextVar[str]("active")
    closed: list[str] = []

    async def events() -> AsyncIterator[int]:
        token = active.set("source")
        try:
            yield 1
        finally:
            active.reset(token)
            closed.append("closed")

    app = App[int, int](
        initial=0,
        view=lambda _: Text("test"),
        subscriptions=lambda _: (stream("feed", events).map(int),),
        update=lambda _, m: Done(m),
    )
    assert asyncio.run(run(app)) == 1
    assert closed == ["closed"]
