import asyncio
from typing import assert_type

import pytest

from tubame import (
    App,
    Button,
    Child,
    Done,
    FullScreen,
    Group,
    Inline,
    Plan,
    Proposal,
    Size,
    Slot,
    State,
    Text,
    Transition,
    VStack,
    none,
)
from tubame.app import inline_frame


def test_terminal_free_transitions() -> None:
    def update(n: int, msg: None) -> Transition[int, None]:
        return (n + 1, none()) if not n else Done(n)

    app = App(initial=0, view=lambda _: Button("a", "OK", on_press=None), update=update)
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
        Inline(0)
    with pytest.raises(ValueError):
        Inline(3, 4)


def test_running_loop_guard() -> None:
    async def check() -> None:
        app = App[int, int](initial=1, view=lambda _: VStack(Text("a")), update=lambda n, _: Done(n))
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
        view=lambda _: Group(layout, VStack(Text("日本語" * 6), Button("ok", "OK", on_press=1))),
        update=lambda n, _: Done(n),
    )
    state = app.start()
    for mode in (Inline(), Inline(max_height=2)):
        for columns, rows in ((7, 18), (18, 2), (12, 4), (2, 1)):
            calls.clear()
            size, frame = inline_frame(state, mode, columns, rows, theme=app.theme)
            assert calls == [Proposal(columns - 1)]
            assert size == state.size(mode, columns, rows)
            assert frame == state.cells(size)
