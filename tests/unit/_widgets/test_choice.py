import pytest

from tubame import Choice, Key, KeyCode, RadioGroup, Select, Tabs
from tubame._events import Emit
from tubame._view.core import view_key

OPTIONS = (Choice("a", "A", 1), Choice("b", "B", 2))


def test_activation_is_separate_from_focus() -> None:
    for group in (RadioGroup, Tabs):
        view = group("v", OPTIONS, 2, on_change=str)
        assert view_key(view, ("v", "a"), Key(KeyCode.RIGHT)) == (("v", "b"), None)
        assert view_key(view, ("v", "a"), "\r")[1] == Emit("1")


def test_cycle() -> None:
    view = Select("x", iter(OPTIONS), 2, on_change=str)
    assert view_key(view, ("x",), " ")[1] == Emit("1")
    assert view_key(view, ("x",), Key(KeyCode.END))[1] == Emit("2")


def test_invalid_choices() -> None:
    for items in ((), OPTIONS * 2, (Choice("x", "a", 1), Choice("y", "b", 1)), OPTIONS[1:]):
        with pytest.raises(ValueError):
            Select("x", items, 1, on_change=str)
