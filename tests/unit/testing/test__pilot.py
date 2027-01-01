"""Terminal-free scenarios with explicit input and completion order."""

import asyncio
from collections.abc import AsyncIterator
from typing import assert_type

import pytest

from tubame.builtin.effects import every
from tubame.builtin.layout import VStack
from tubame.builtin.widgets import Button, TextField
from tubame.core import (
    App,
    Done,
    FullScreen,
    Inline,
    Key,
    KeyCode,
    Mouse,
    MouseButton,
    ScrollView,
    Size,
    State,
    Subscription,
    Text,
    Transition,
    batch,
    cancel,
    cancel_scope,
    none,
    stream,
    task,
)
from tubame.testing import Pilot


def test_selection_paste_navigation_final_frame_and_rejected_input() -> None:
    app = App[str, str](
        initial="京都",
        view=lambda value: VStack(TextField("city", value, on_change=str), Button("save", "Save", on_press="save")),
        update=lambda model, msg: Done(model.upper()) if msg == "save" else (msg, none()),
    )
    screen = Pilot(app)
    assert_type(screen, Pilot[str, str])
    assert_type(screen.state, State[str, str])
    before = screen.state
    screen.press(Key("a", ctrl=True))
    assert screen.state.selection == (0, 2)
    screen.paste("tokyo")
    assert before.model == "京都" and screen.state.model == "tokyo"
    screen.press(KeyCode.TAB, "\r")
    assert screen.done
    screen.expect_text("TOKYO")
    screen.expect_focus("save")
    with pytest.raises(RuntimeError, match="Done"):
        screen.press("x")
    assert screen.state.model == "TOKYO"


def test_click_wheel_and_measured_resize() -> None:
    body = VStack(ScrollView(Text("zero\none\ntwo\nthree\nfour"), height=2), Button("ok", "OK", on_press=3))
    app = App[int, int](initial=0, view=lambda _: body, update=lambda _, n: Done(n))
    screen = Pilot(app, columns=24, rows=5)
    screen.mouse(Mouse(1, 0, MouseButton.WHEEL_DOWN))
    screen.expect_text("three\nfour")
    screen.resize(16, 4)
    assert screen.size == Size(16, 4)
    screen.click(3, 2)
    assert screen.done and screen.state.model == 3


@pytest.mark.parametrize("mode", [Inline(), FullScreen()])
def test_mode_limits_and_invalid_resize(mode: Inline | FullScreen) -> None:
    app = App[int, int](initial=0, view=lambda n: Text("abcdef" * n), update=lambda _, n: (n, none()))
    screen = Pilot(app, columns=7, rows=5, mode=mode)
    screen.send(3)
    expected = Size(6, 3) if isinstance(mode, Inline) else Size(7, 5)
    assert screen.size == expected
    with pytest.raises(ValueError, match="too small"):
        screen.resize(0, 0)
    assert screen.size == expected
    with pytest.raises(RuntimeError, match="FullScreen"):
        screen.click(1, 0)


def test_failures_include_actual_focus_and_numbered_rows() -> None:
    app = App[int, int](initial=0, view=lambda _: Button("save", "Save", on_press=1), update=lambda _, n: Done(n))
    screen = Pilot(app, columns=22, rows=3)
    with pytest.raises(AssertionError, match="missing visible text") as caught:
        screen.expect_text("Cancel")
    diagnostic = str(caught.value)
    assert "22x3 focus=('save',)" in diagnostic and "0 |" in diagnostic and "Save" in diagnostic
    with pytest.raises(AssertionError, match="expected focus: .*other"):
        screen.expect_focus("other")
    with pytest.raises(ValueError, match="active paths.*save"):
        screen.state.focused("other")


def test_explicit_jobs_preserve_order_and_cancel_whole_subtrees() -> None:
    calls: list[int] = []

    async def load(n: int) -> int:
        calls.append(n)
        return n

    def update(model: int, msg: int) -> Transition[int, int]:
        if msg == 0:
            return model, batch(
                task(lambda: load(0), key="k"),
                task(lambda: load(1), key="k"),
                task(lambda: load(2)),
                task(lambda: load(3)),
                batch(task(lambda: load(4)), task(lambda: load(5), key="k")).scope("inner").scope("left"),
                task(lambda: load(6), key="k").scope("left/inner"),
            )
        if msg == -1:
            return model, batch(cancel_scope("left"), cancel("k"))
        return Done(model) if msg == -2 else (model + msg, none())

    screen = Pilot(App(initial=0, view=lambda n: Text(str(n)), update=update))
    screen.expect_focus()
    screen.send(0)
    assert not calls
    assert screen.jobs[:3] == (((), "k"), ((), None), ((), None))
    screen.complete(10, key="k")
    assert not calls and screen.state.model == 10
    asyncio.run(screen.run_job())
    assert calls == [2]
    screen.send(-1)
    assert screen.jobs == (((), None), (("left/inner",), "k"))
    with pytest.raises(AssertionError, match="no waiting job"):
        screen.complete(1, key="k")
    asyncio.run(screen.run_job(key="k", path=("left/inner",)))
    assert calls == [2, 6] and screen.state.model == 18
    screen.send(-2)
    assert screen.done and not screen.jobs


def test_running_result_is_discarded_on_replacement_and_failure_consumes_job() -> None:
    async def scenario() -> None:
        started = asyncio.Event()
        release = asyncio.Event()

        async def fetch(n: int) -> int:
            if n == 1:
                started.set()
                await release.wait()
                return 99
            raise LookupError("failed")

        def update(model: int, n: int) -> Transition[int, int]:
            return n, task(lambda: fetch(n), key="fetch")

        screen = Pilot(App(initial=0, view=lambda n: Text(str(n)), update=update))
        screen.send(1)
        old = asyncio.create_task(screen.run_job(key="fetch"))
        await started.wait()
        screen.send(2)
        release.set()
        await old
        assert screen.state.model == 2
        with pytest.raises(LookupError, match="failed"):
            await screen.run_job(key="fetch")
        assert not screen.jobs

    asyncio.run(scenario())


def test_subscriptions_are_retained_without_starting_sources() -> None:
    started: list[int] = []

    async def events() -> AsyncIterator[int]:
        started.append(1)
        yield 3

    app = App[int, int](
        initial=0,
        view=lambda n: Text(str(n)),
        update=lambda _, n: Done(n) if n == 3 else (n, none()),
        subscriptions=lambda n: (stream("feed", events, revision=n // 2),),
    )
    screen = Pilot(app)
    assert_type(screen.subscriptions, tuple[Subscription[int], ...])
    first = screen.subscriptions[0]
    screen.send(1)
    assert screen.subscriptions[0] is first
    screen.send(2)
    assert screen.subscriptions[0] is not first
    screen.send(3)
    assert screen.done and not screen.subscriptions and not started
    source = every("tick", 1, 0)
    with pytest.raises(ValueError, match="duplicate subscription key"):
        Pilot(App[int, int](initial=0, view=app.view, update=app.update, subscriptions=lambda _: (source, source)))


def test_cancelled_await_consumes_only_the_running_job() -> None:
    async def scenario() -> None:
        started = asyncio.Event()

        async def load() -> int:
            started.set()
            await asyncio.Event().wait()
            return 0

        screen = Pilot(
            App[int, int](
                initial=0, view=lambda _: Text("jobs"), update=lambda _, n: (n, batch(task(load), task(load)))
            )
        )
        screen.send(1)
        operation = asyncio.create_task(screen.run_job())
        await started.wait()
        operation.cancel()
        with pytest.raises(asyncio.CancelledError):
            await operation
        assert screen.jobs == (((), None),)
        assert screen.state.model == 1

    asyncio.run(scenario())


def test_focus_diagnostic_is_bounded_without_building_lazy_rows() -> None:
    from typing import Never

    from tubame.builtin.widgets import ListView
    from tubame.core import View

    def unexpected(_: int) -> View[Never]:
        raise AssertionError("focus lookup must not build labels")

    rows = ListView("items", range(10000), key=str, content=unexpected, on_select=int)
    state = App[int, int](initial=0, view=lambda _: rows, update=lambda _, item: Done(item)).start()
    with pytest.raises(ValueError) as error:
        state.focused("missing")
    message = str(error.value)
    assert "missing" in message and "('items', '4')" in message
    assert "('items', '5')" not in message and message.endswith("...")


def test_invalid_desired_sources_leave_previous_snapshot_intact() -> None:
    source = every("refresh", 1, 1)
    screen = Pilot(
        App[int, int](
            initial=0,
            view=lambda n: Text(str(n)),
            update=lambda _, n: (n, none()),
            subscriptions=lambda n: (source, source) if n else (source,),
        )
    )
    before = screen.state
    with pytest.raises(ValueError, match="duplicate subscription key"):
        screen.send(1)
    assert screen.state is before and screen.subscriptions == (source,)
