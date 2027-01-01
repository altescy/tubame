import pytest

from tests.support.views import message, navigate
from tubame.builtin.widgets import Choice, RadioGroup, Select, Tabs
from tubame.core import Key, KeyCode

OPTIONS = (Choice("a", "A", 1), Choice("b", "B", 2))


def test_activation_is_separate_from_focus() -> None:
    for group in (RadioGroup, Tabs):
        view = group("v", OPTIONS, 2, on_change=str)
        assert navigate(view, ("v", "a"), Key(KeyCode.RIGHT)) == ("v", "b")
        assert message(view, ("v", "a"), "\r") == "1"


def test_cycle() -> None:
    view = Select("x", iter(OPTIONS), 2, on_change=str)
    assert message(view, ("x",), " ") == "1"
    assert message(view, ("x",), Key(KeyCode.END)) == "2"


def test_invalid_choices() -> None:
    for items in ((), OPTIONS * 2, (Choice("x", "a", 1), Choice("y", "b", 1)), OPTIONS[1:]):
        with pytest.raises(ValueError):
            Select("x", items, 1, on_change=str)
