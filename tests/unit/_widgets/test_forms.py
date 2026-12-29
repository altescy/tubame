from typing import assert_type

from tubame import Checkbox, Key, KeyCode, Switch, TextArea, View
from tubame._events import Emit
from tubame._view.core import view_key


def test_controlled_toggles() -> None:
    calls: list[bool] = []
    box = Checkbox("x", "Show", False, on_change=calls.append)
    assert_type(box, View[None])
    assert calls == []
    assert view_key(box, ("x",), " ")[1] == Emit(None)
    assert calls == [True]
    toggle = Switch("s", "Sort", True, on_change=str)
    assert view_key(toggle, ("s",), Key(KeyCode.LEFT))[1] == Emit("False")
    assert view_key(toggle, ("s",), Key(KeyCode.RIGHT))[1] == Emit("True")


def test_area_enter() -> None:
    assert view_key(TextArea("x", "a", on_change=str), ("x",), "\r")[1] == Emit("a\n")
