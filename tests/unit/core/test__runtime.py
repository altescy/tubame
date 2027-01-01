import asyncio
from collections.abc import Callable, Generator
from contextlib import contextmanager

import pytest

from tubame.core import App, Done, Input, Key, Pressable, Text, Transition, batch, none, task
from tubame.core._events import End
from tubame.core._runtime import drive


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

        app = App(initial=0, view=lambda _: Pressable("start", Text("Start"), on_press="start"), update=update)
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
            view=lambda _: Pressable("go", Text("Go"), on_press="go"),
            update=lambda n, _: (n, batch(task(fail), task(waiting))),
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

    app = App[int, str](
        initial=0, view=lambda _: Pressable("go", Text("Go"), on_press="go"), update=lambda n, _: Done(n)
    )
    with pytest.raises(EOFError):
        asyncio.run(drive(app, app.start(), lambda _: None, eof))


def test_wheel_bursts_preserve_fifo_and_binding_delivery() -> None:
    from tubame.core import FullScreen, Mouse, MouseButton, ScrollView, Size, State, Step, Text, View
    from tubame.core._app import Renderer

    size = Size(12, 4)
    down = Mouse(0, 0, MouseButton.WHEEL_DOWN)
    up = Mouse(0, 0, MouseButton.WHEEL_UP)

    @contextmanager
    def inputs(put: Callable[[Input | End], None]) -> Generator[None]:
        for event in [down] * 7 + [up, Mouse(0, 1, MouseButton.WHEEL_UP), Key("q")]:
            put(event)
        yield

    def run(content: View[str], *, messages: int = 0) -> list[int]:
        app = App[int, str](
            initial=0,
            view=lambda _: content.bind(Key("q"), "quit"),
            update=lambda n, msg: Done(n) if msg == "quit" else (n + 1, none()),
        )
        renderer = Renderer()
        steps: list[int] = []

        def draw(s: State[int, str]) -> None:
            renderer.render(s, FullScreen(mouse=True), 12, 4)

        def pointer(s: State[int, str], event: Mouse, count: int) -> Step[int, str]:
            steps.append(count)
            return renderer.pointer(app, s, event, size, count)

        assert asyncio.run(drive(app, app.start(), draw, inputs, mouse=pointer)) == messages
        return steps

    rows = ScrollView(Text("\n".join(map(str, range(50)))), height=4)
    assert run(rows) == [6, 1, 1, 1]
    assert run(ScrollView(rows.scope("inner"), height=3)) == [1] * 9
    bound = ScrollView(Pressable("item", Text("Item"), on_press="hit").bind(MouseButton.WHEEL_DOWN, "hit"), height=4)
    assert run(bound, messages=7) == [1] * 9
