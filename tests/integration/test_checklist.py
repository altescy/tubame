from examples.checklist import app
from tubame import Done, Key, KeyCode, Mouse, MouseButton, Size


def test_expanded_rows_reorder_and_click() -> None:
    size = Size(36, 10)
    initial = app.start()
    opened = app.key(initial, Key(KeyCode.RIGHT))
    assert not isinstance(opened, Done)
    state = opened[0]
    assert state.model.expanded == {"tests"}
    assert "supported" in state.lines(size)[2]
    assert state.hit_test(size, 35, 2) == ("tasks", "tests")
    clicked = app.mouse(state, Mouse(35, 2), size)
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
    assert " [x] Run tests" in closed[0].lines(size)[5]
    moved = app.mouse(closed[0], Mouse(0, 5, MouseButton.WHEEL_UP), size)
    assert not isinstance(moved, Done)
    assert moved[0].focus == ("tasks", "docs")
    assert app.key(moved[0], "q") == Done(moved[0].model)
