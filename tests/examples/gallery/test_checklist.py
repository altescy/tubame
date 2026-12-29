from typing import assert_type

from examples.gallery.checklist import Details, Model, Toggle, app, task_rows
from tubame import App, Done, FullScreen, Inline, Key, KeyCode, Mouse, MouseButton, Size, View, VStack, none


def test_expanded_rows_reorder_and_click() -> None:
    size = Size(36, 10)
    initial = app.start()
    opened = app.key(initial, Key(KeyCode.RIGHT))
    assert not isinstance(opened, Done)
    state = opened[0]
    assert state.model.expanded == {"tests"}
    assert "supported" in state.lines(size)[2]
    assert state.hit_test(size, 35, 2) == ("tasks", "tests")
    clicked = app.mouse(state, Mouse(35, 2), size=size)
    assert not isinstance(clicked, Done)
    assert clicked[0].model.checked == {"tests"}
    flipped = app.key(clicked[0], "r")
    assert not isinstance(flipped, Done)
    last = flipped[0]
    assert last.focus == initial.focus
    assert last.model.tasks[-1].id == "tests"
    assert last.hit_test(size, 2, 5) == last.focus
    closed = app.key(last, Key(KeyCode.LEFT))
    assert not isinstance(closed, Done)
    assert not closed[0].model.expanded
    assert " ✓ Run tests" in closed[0].lines(size)[5]
    moved = app.mouse(closed[0], Mouse(0, 5, MouseButton.WHEEL_UP), size=size)
    assert not isinstance(moved, Done)
    assert moved[0].focus == last.focus
    assert app.key(moved[0], "q") == Done(moved[0].model)


def test_custom_tasks_embed_with_independent_focus_and_messages() -> None:
    model = app.initial
    body = VStack(task_rows(model).scope("left"), task_rows(model).map(lambda msg: msg.id).scope("right"))
    assert_type(body, View[Toggle | Details | str])
    host = App[Model, Toggle | Details | str](
        initial=model, view=lambda _: body, update=lambda m, msg: Done(m) if msg == "build" else (m, none())
    )
    state = host.snapshot(model, focus=("right", "tasks", "build"))
    assert state.focus == ("right", "tasks", "build")
    for mode in (Inline(), FullScreen()):
        size = state.size(mode, 80, 16)
        assert state.hit_test(size, 0, 8) == state.focus
    assert host.key(state, " ") == Done(model)
