import asyncio
from typing import assert_type

import pytest

from tubame.core import (
    App,
    Child,
    Done,
    EditableText,
    FullScreen,
    Group,
    Inline,
    Key,
    KeyCode,
    Plan,
    Pressable,
    Proposal,
    Size,
    Slot,
    State,
    Text,
    Theme,
    Transition,
    View,
    batch,
    cancel,
    none,
    request_focus,
)
from tubame.core._app import inline_frame
from tubame.core.layout import Stack


def test_terminal_free_transitions() -> None:
    def update(n: int, msg: None) -> Transition[int, None]:
        return (n + 1, none()) if not n else Done(n)

    app = App(initial=0, view=lambda _: Pressable("a", Text("OK"), on_press=None), update=update)
    state = app.start()
    assert_type(state, State[int, None])
    ignored = app.key(state, "z")
    assert not isinstance(ignored, Done)
    assert ignored[0].model == 0
    sent = app.key(state, "\r")
    assert not isinstance(sent, Done)
    assert sent[0].model == 1
    assert app.send(sent[0], None) == Done(1)
    assert app.start().model == 0
    for key in ("", "ab"):
        with pytest.raises(ValueError):
            app.key(state, key)


def test_screen_size() -> None:
    state = App[int, int](initial=1, view=lambda _: Text("abc\ndef"), update=lambda n, _: Done(n)).start()
    assert state.focus is None
    assert state.size(Inline(), 5, 20) == Size(4, 2)
    assert state.size(Inline(max_height=3), 3, 20) == Size(2, 3)
    assert state.size(Inline(height=30), 3, 20) == Size(2, 20)
    assert state.size(FullScreen(), 3, 20) == Size(3, 20)
    with pytest.raises(ValueError):
        state.size(Inline(), 1, 4)
    with pytest.raises(ValueError):
        Inline(height=0)
    with pytest.raises(ValueError):
        Inline(height=3, max_height=4)


def test_running_loop_guard() -> None:
    async def check() -> None:
        app = App[int, int](initial=1, view=lambda _: Group(Stack("y"), Text("a")), update=lambda n, _: Done(n))
        with pytest.raises(RuntimeError, match="run_async"):
            app.run(Inline())

    asyncio.run(check())


def test_automatic_inline_matches_snapshots() -> None:
    calls: list[Proposal] = []

    def layout(p: Proposal, children: tuple[Child, ...]) -> Plan:
        calls.append(p)
        size = children[0].measure(p)
        return Plan(size, (Slot(0, 0, p),))

    app = App[int, int](
        initial=0,
        view=lambda _: Group(layout, Group(Stack("y"), Text("日本語" * 6), Pressable("ok", Text("OK"), on_press=1))),
        update=lambda n, _: Done(n),
    )
    state = app.start()
    for mode in (Inline(), Inline(max_height=2)):
        for columns, rows in ((7, 18), (18, 2), (12, 4), (2, 1)):
            calls.clear()
            size, frame = inline_frame(state, mode, columns, rows, theme=Theme())
            assert calls == [Proposal(columns - 1)]
            assert size == state.size(mode, columns, rows)
            assert frame == state.cells(size)


def test_snapshot_uses_supplied_focus_and_fresh_session_state() -> None:
    def view(model: str) -> View[str]:
        return Group(
            Stack("y"), EditableText("query", model, on_change=str), Pressable("go", Text("Go"), on_press="run")
        )

    app = App[str, str](initial="abc", view=view, update=lambda _, s: (s, none()), initial_focus=("go",))
    assert app.start().focus == ("go",)
    state = app.snapshot("abc")
    assert_type(state, State[str, str])
    assert state.focus == ("query",)
    step = app.key(state, Key(KeyCode.HOME))
    assert not isinstance(step, Done) and step[0].cursor == 0
    rebuilt = app.snapshot("next", focus=step[0].focus)
    assert rebuilt.cursor is None and rebuilt.lines(Size(20, 2))[0].strip() == "next_"
    assert app.snapshot("x", focus=("gone",)).focus == ("query",)
    assert app.snapshot("x", focus=("go",)).focus == ("go",)
    with pytest.raises(ValueError, match="gone"):
        rebuilt.focused("gone")


def test_send_consumes_only_focus() -> None:
    def view(enabled: bool) -> View[str]:
        return Group(
            Stack("y"),
            Pressable("first", Text("A"), on_press="show"),
            Pressable("next", Text("B"), on_press="again").disabled(not enabled),
        ).scope("pane")

    def update(enabled: bool, msg: str) -> Transition[bool, str]:
        target = "missing" if msg == "missing" else "next"
        return True, batch(cancel("old"), request_focus(target)).scope("pane").map(str)

    app = App(initial=False, view=view, update=update)
    step = app.key(app.start(), "\r")
    assert not isinstance(step, Done)
    state, command = step
    assert state.focus == ("pane", "next")
    assert command.focus is None
    keys: list[str | None] = []
    command.visit(lambda path, key, job: keys.append(key))
    assert keys == ["old"]
    missing = app.send(state, "missing")
    assert not isinstance(missing, Done) and missing[0].focus == state.focus
