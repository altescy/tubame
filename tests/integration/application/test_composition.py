"""Exercise independently owned children through the live application driver."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import nullcontext

from tubame.core import App, Done, Scope, Subscription, Text, Transition, batch, none, stream, task
from tubame.core._runtime import drive


def test_removing_one_child_keeps_sibling_job_and_source_alive() -> None:
    async def scenario() -> None:
        left = Scope[str, str]("left", lambda msg: "left:" + msg)
        right = Scope[str, str]("right", lambda msg: "right:" + msg)
        started = asyncio.Event()
        cancelled = asyncio.Event()
        closed = asyncio.Event()
        starts: list[str] = []

        async def obsolete() -> str:
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
            return "obsolete"

        async def survivor() -> str:
            await cancelled.wait()
            await closed.wait()
            return "complete"

        async def first() -> AsyncIterator[str]:
            starts.append("left")
            try:
                yield "start"
                await started.wait()
                yield "remove"
                await asyncio.Event().wait()
            finally:
                closed.set()

        async def second() -> AsyncIterator[str]:
            starts.append("right")
            await closed.wait()
            yield "ready"

        def sources(events: tuple[str, ...]) -> tuple[Subscription[str], ...]:
            keep = right(stream("feed", second))
            if "left:remove" in events:
                return (keep,)
            return left(stream("feed", first)), keep

        def update(events: tuple[str, ...], msg: str) -> Transition[tuple[str, ...], str]:
            events = (*events, msg)
            if msg == "left:start":
                return events, batch(left(task(obsolete, key="load")), right(task(survivor, key="load")))
            if msg == "left:remove":
                return events, left.cancel_jobs()
            assert msg in ("right:ready", "right:complete")
            if len(events) == 4:
                return Done(events)
            return events, none()

        app = App[tuple[str, ...], str](initial=(), view=lambda _: Text("parent"), update=update, subscriptions=sources)
        async with asyncio.timeout(3):
            result = await drive(app, app.start(), lambda _: None, lambda _: nullcontext())
        assert result[:2] == ("left:start", "left:remove")
        assert set(result[2:]) == {"right:complete", "right:ready"}
        assert sorted(starts) == ["left", "right"]

    asyncio.run(scenario())


def test_scoped_child_requests_move_only_its_own_focus_and_viewport() -> None:
    from tubame.builtin.layout import VStack
    from tubame.builtin.widgets import Button
    from tubame.core import ScrollView, Size, request_focus, request_scroll

    left = Scope[int, str]("left", lambda n: f"left:{n}")
    right = Scope[int, str]("right", lambda n: f"right:{n}")
    pane = VStack(
        Button("start", "Start", on_press=1),
        ScrollView(Text("one\ntwo\nthree"), height=1).scope("lines"),
        Button("end", "End", on_press=2),
    )
    body = VStack(left(pane), right(pane))

    def update(model: str, msg: str) -> Transition[str, str]:
        assert msg == "right:1"
        return msg, right(batch(request_focus("end"), request_scroll("lines", by="end")))

    app = App(initial="", view=lambda _: body, update=update)
    size = Size(24, 6)
    state = app.start().focused("right", "start")
    result = app.key(state, "\r", size=size)
    assert not isinstance(result, Done)
    changed = result[0]
    assert changed.focus == ("right", "end")
    assert changed.lines(size)[1].strip() == "one"
    assert changed.lines(size)[4].strip() == "three"
