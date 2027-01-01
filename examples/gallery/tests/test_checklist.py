from typing import assert_type

from tubame.builtin.layout import VStack
from tubame.core import App, Done, FullScreen, Inline, Key, KeyCode, Mouse, MouseButton, Size, View, none

from gallery.checklist import Details, Model, Toggle, app, task_rows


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


def test_add_task_edit_cancel_and_focus() -> None:
    from tubame.testing import Pilot

    pilot = Pilot(app)
    pilot.press(KeyCode.DOWN, KeyCode.DOWN)
    pilot.expect_focus("tasks", "types")
    pilot.press("a", "x", KeyCode.TAB)
    pilot.expect_focus("add", "save")
    pilot.press(KeyCode.ESCAPE)
    pilot.expect_focus("tasks", "types")
    pilot.press("a")
    pilot.expect_focus("add", "title")
    pilot.expect_text("Task: _")
    pilot.press("\r")
    pilot.expect_focus("add", "title")
    pilot.paste("Plan 日本")
    pilot.press(KeyCode.TAB)
    pilot.expect_text("[ Add ]")
    pilot.press("\r")
    pilot.expect_focus("tasks", "new-6")
    pilot.expect_text("Plan 日本")
    pilot.press(" ", "r", "a", "q", KeyCode.ESCAPE)
    assert pilot.state.model.checked == {"new-6"}
    assert len(pilot.state.model.tasks) == 7
    assert pilot.state.model.draft is None
