from typing import Never

import pytest

from tests.support.views import message, snapshot
from tubame.builtin.widgets import Column, Table
from tubame.core import Size, Text, View


def test_columns() -> None:
    with pytest.raises(ValueError):
        Table("t", ["a"], key=str, columns=(), on_select=len)
    view = Table("t", ["aa"], key=str, columns=[Column[str]("Key", Text)], on_select=len)
    assert message(view, ("t", "aa"), "\r") == 2


def test_cells_follow_projection_and_retain_their_own_items() -> None:
    calls: list[int] = []

    def cell(item: int) -> View[Never]:
        calls.append(item)
        return Text(str(item))

    view = Table("t", iter(range(1000)), key=str, columns=iter((Column[int]("ID", cell),)), on_select=int, height=3)
    assert not calls
    tree = snapshot(view, ("t", "999"))
    assert not calls
    tree.cells(Size(24, 4))
    assert calls == [997, 998, 999]
    calls.clear()
    snapshot(view, ("t", "1")).cells(Size(24, 4))
    assert calls == [0, 1, 2]
