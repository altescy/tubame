"""Exercise the parent and its two children through public transitions."""

from collections.abc import Awaitable, Callable

from tubame.core import Done, KeyCode
from tubame.testing import Pilot

from gallery.dual_picker import Found, InPane, Window, app, subscriptions


def test_dual_picker() -> None:
    screen = Pilot(app)
    screen.press("k", KeyCode.TAB, "l")
    screen.send(Window.REVERSE)
    screen.expect_focus("Destination", "query")
    assert [s.path for s in screen.subscriptions] == [("Destination",), ("Origin",)]
    assert screen.jobs == ((("Origin",), "load"), (("Destination",), "load"))
    screen.send(Window.TOGGLE)
    assert screen.jobs == ((("Destination",), "load"),)
    assert [s.path for s in screen.subscriptions] == [("Destination",)]
    screen.send(Window.TOGGLE)
    screen.expect_focus("Origin", "query")
    screen.complete(InPane("Destination", Found(("London",))), path=("Destination",), key="load")
    assert not screen.jobs and not screen.subscriptions
    destination, origin = screen.state.model
    assert destination.picker and destination.picker.matches == ("London",)
    assert origin.picker and not origin.picker.matches


def test_pane_scope_uses_the_same_name_for_local_work_and_messages() -> None:
    import asyncio

    from tubame.builtin.effects import every
    from tubame.builtin.widgets import Button
    from tubame.core import App, task

    from gallery.dual_picker import Action, Pane

    async def tick() -> Action:
        return Action.TICK

    async def scenario(name: str) -> None:
        scope = Pane(name).scope
        expected = InPane(name, Action.TICK)
        child = scope(Button("tick", "Tick", on_press=Action.TICK))
        parent = App[str, InPane](initial="", view=lambda _: child, update=lambda _, msg: Done(msg.name))
        state = parent.start()
        assert state.focus == (name, "tick")
        assert parent.key(state, "\r") == Done(name)
        source = scope(every("tick", 1, Action.TICK))
        assert source.path == (name,)
        work = scope(task(tick, key="load"))
        pending: list[Awaitable[InPane]] = []

        def collect(path: tuple[str, ...], key: str | None, start: Callable[[], Awaitable[InPane]] | None) -> None:
            assert path == (name,) and key == "load" and start is not None
            pending.append(start())

        work.visit(collect)
        assert await pending[0] == expected

    for name in ("Origin", "Destination"):
        asyncio.run(scenario(name))


def test_retained_source_does_not_capture_the_old_picker() -> None:
    import gc
    from weakref import ref

    from gallery.dual_picker import Pane, Picker

    pane = Pane("Reused", Picker(query="old", busy=True))
    assert pane.picker is not None
    old = ref(pane.picker)
    sources = subscriptions((pane,))
    del pane
    gc.collect()
    assert old() is None
    assert sources[0].path == ("Reused",)
