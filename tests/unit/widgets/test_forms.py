from typing import assert_type

from tubame import Checkbox, Key, KeyCode, Switch, TextArea, View
from tubame._events import Emit


def test_controlled_toggles() -> None:
    calls: list[bool] = []
    box = Checkbox("x", "Show", False, on_change=calls.append)
    assert_type(box, View[None])
    assert calls == []
    assert box.dispatch(("x",), " ")[1] == Emit(None)
    assert calls == [True]
    toggle = Switch("s", "Sort", True, on_change=str)
    assert toggle.dispatch(("s",), Key(KeyCode.LEFT))[1] == Emit("False")
    assert toggle.dispatch(("s",), Key(KeyCode.RIGHT))[1] == Emit("True")


def test_area_enter() -> None:
    assert TextArea("x", "a", on_change=str).dispatch(("x",), "\r")[1] == Emit("a\n")
