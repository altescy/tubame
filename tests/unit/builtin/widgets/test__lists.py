from collections.abc import Iterator
from typing import Never

import pytest

from tests.support.views import message, snapshot
from tubame.builtin.widgets import ListView
from tubame.core import Size, Text, View


def test_list_keys() -> None:
    view = ListView("ids", iter(("b", "a")), key=str, content=Text, on_select=len)
    assert message(view, ("ids", "a"), "\r") == 1
    with pytest.raises(ValueError):
        ListView("ids", ("a", "a"), key=str, content=Text, on_select=len)
    assert snapshot(ListView("ids", tuple[str](), key=str, content=Text, on_select=len), None).focus is None


def test_offscreen_activation_and_validation_do_not_build_content() -> None:
    def fail(item: str) -> View[Never]:
        raise ValueError(f"projected {item}")

    view = ListView("ids", iter(("a", "b")), key=str, content=fail, on_select=str.upper, height=1)
    assert message(view, ("ids", "b"), "\r") == "B"
    tree = snapshot(view, ("ids", "b"))
    with pytest.raises(ValueError, match="projected b"):
        tree.cells(Size(20, 1))
    with pytest.raises(ValueError, match="duplicate control path"):
        ListView("ids", ("a", "b", "b"), key=str, content=fail, on_select=len, height=1)


def test_key_validation_precedes_the_next_item() -> None:
    def items() -> Iterator[str]:
        yield "first"
        yield ""
        raise AssertionError("read past an invalid key")

    with pytest.raises(ValueError, match="nonempty"):
        ListView("ids", items(), key=str, content=Text, on_select=str)
