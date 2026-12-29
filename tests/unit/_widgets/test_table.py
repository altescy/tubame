from typing import Never

import pytest

from tubame import Column, Table, Text, View
from tubame._events import Emit
from tubame._view.core import project, view_key


def test_columns() -> None:
    with pytest.raises(ValueError):
        Table("t", ["a"], key=str, columns=(), on_select=len)
    view = Table("t", ["aa"], key=str, columns=[Column[str]("Key", Text)], on_select=len)
    assert view_key(view, ("t", "aa"), "\r")[1] == Emit(2)


def test_cells_follow_projection_and_retain_their_own_items() -> None:
    calls: list[int] = []

    def cell(item: int) -> View[Never]:
        calls.append(item)
        return Text(str(item))

    view = Table("t", iter(range(1000)), key=str, columns=iter((Column[int]("ID", cell),)), on_select=int, height=3)
    assert not calls
    project(view, ("t", "999"))
    assert calls == [997, 998, 999]
    calls.clear()
    project(view, ("t", "1"))
    assert calls == [0, 1, 2]
