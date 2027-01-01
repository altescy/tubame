from typing import assert_type

from tests.support.views import message
from tubame.builtin.widgets import Checkbox, Switch, TextArea
from tubame.core import Key, KeyCode, View


def test_controlled_toggles() -> None:
    calls: list[bool] = []
    box = Checkbox("x", "Show", False, on_change=calls.append)
    assert_type(box, View[None])
    assert calls == []
    assert message(box, ("x",), " ") is None
    assert calls == [True]
    toggle = Switch("s", "Sort", True, on_change=str)
    assert message(toggle, ("s",), Key(KeyCode.LEFT)) == "False"
    assert message(toggle, ("s",), Key(KeyCode.RIGHT)) == "True"


def test_area_enter() -> None:
    assert message(TextArea("x", "a", on_change=str), ("x",), "\r") == "a\n"
