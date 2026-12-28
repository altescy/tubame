import asyncio
from collections.abc import Callable, Generator
from contextlib import contextmanager

import pytest

from tubame import App, Button, Done, Input, Key, Transition, attempt, batch, none, task
from tubame._events import End
from tubame._runtime import drive


@contextmanager
def input_key(put: Callable[[Input | End], None]) -> Generator[None]:
    put(Key("\r"))
    yield


def test_same_model_jobs_and_cancel_pending() -> None:
    async def scenario() -> None:
        started = asyncio.Event()
        cleaned = asyncio.Event()

        async def pending() -> str:
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaned.set()
            return "unreachable"

        async def faster() -> str:
            await started.wait()
            return "finish"

        def update(n: int, msg: str) -> Transition[int, str]:
            if msg == "start":
                return n, batch(task(pending), task(faster), task(faster))
            assert msg == "finish"
            return Done(n + 1) if n else (1, none())

        app = App(initial=0, view=lambda _: Button("start", "Start", on_press="start"), update=update)
        frames: list[int] = []
        async with asyncio.timeout(2):
            result = await drive(app, app.start(), lambda s: frames.append(s.model), input_key)
        assert result == 2
        assert frames == [0, 0, 1, 2]
        assert cleaned.is_set()

    asyncio.run(scenario())


def test_job_failure_cancels_sibling() -> None:
    async def scenario() -> None:
        started = asyncio.Event()
        cleaned = asyncio.Event()

        async def waiting() -> str:
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaned.set()
            return "never"

        async def fail() -> str:
            await started.wait()
            raise ValueError("job failed")

        app = App[int, str](
            initial=0,
            view=lambda _: Button("go", "Go", on_press="go"),
            update=lambda n, _: (n, batch(task(fail), attempt(waiting, catch=Exception, success=str, failure=str))),
        )
        async with asyncio.timeout(2):
            with pytest.raises(ValueError, match="job failed"):
                await drive(app, app.start(), lambda _: None, input_key)
        assert cleaned.is_set()

    asyncio.run(scenario())


def test_eof_is_not_acceptance() -> None:
    @contextmanager
    def eof(put: Callable[[Input | End], None]) -> Generator[None]:
        put(End(EOFError()))
        yield

    app = App[int, str](initial=0, view=lambda _: Button("go", "Go", on_press="go"), update=lambda n, _: Done(n))
    with pytest.raises(EOFError):
        asyncio.run(drive(app, app.start(), lambda _: None, eof))
