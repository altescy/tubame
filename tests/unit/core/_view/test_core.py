from typing import Never, assert_type

import pytest

from tubame.core import (
    App,
    ControlState,
    Done,
    EditableText,
    Group,
    LogView,
    Pressable,
    Proposal,
    ScrollView,
    Size,
    Text,
    View,
)
from tubame.core._events import Emit
from tubame.core._render.geometry import Scroll, solve
from tubame.core._view.core import project, routes_of, view_key
from tubame.core.layout import Stack


def test_map_scope_and_types() -> None:
    a = Pressable("run", Text("OK"), on_press=2)
    b = EditableText("name", "E", on_change=str)
    assert_type(Text("plain"), View[Never])
    assert_type(Group(Stack("x"), Text("title"), a, b), View[int | str])
    control = a.scope("side").map(lambda n: n + 1).map(str)
    path = ("side", "run")
    assert routes_of(control).resolve(None) == path
    for key in ("x", " ", "\t"):
        assert view_key(control, path, key) == view_key(a.map(lambda n: str(n + 1)).scope("side"), path, key)
    assert view_key(control, path, "\n") == (path, Emit("3"))


def test_window_limits_projection_but_retains_routes() -> None:
    calls: list[int] = []

    def row(i: int) -> View[int]:
        def project(control: ControlState) -> View[Never]:
            calls.append(i)
            return Text(f"{control.focused}:{i}").expand()

        return Pressable(str(i), project, on_press=i)

    view = ScrollView(Group(Stack("y"), *(row(i) for i in range(1000))).map(str), height=3).scope("items")
    tree = project(view, ("items", "954"))
    assert calls == [952, 953, 954]
    assert tree.selected == (0, 954)
    assert routes_of(view).resolve(("items", "2")) == ("items", "2")
    assert view_key(view, ("items", "954"), "\t")[0] == ("items", "955")
    assert solve(tree.root, Proposal(25)).plan.size == Size(25, 3)
    assert calls == [952, 953, 954]


def test_offset_and_gaps_keep_full_stack() -> None:
    rows = tuple(Pressable(str(i), Text("ok"), on_press=i) for i in range(10))
    for view in (
        ScrollView(Group(Stack("y"), *rows), height=2, offset=1),
        ScrollView(Group(Stack("y"), *rows), height=2, offset=None),
        ScrollView(Group(Stack("y"), *rows), height=2, follow_focus=False),
        ScrollView(Group(Stack("y", gap=1), *rows), height=2),
    ):
        root = project(view, ("7",)).root
        assert isinstance(root, Scroll) and root.window is None


def test_tail_follows_wrapped_rows() -> None:
    app = App[int, int](
        initial=0, view=lambda _: LogView(iter(["old", "a", "日bcde"]), height=2, limit=2), update=lambda n, _: Done(n)
    )
    assert app.start().lines(Size(3, 2)) == ("日b", "cde")
    assert app.start().lines(Size(6, 2)) == ("a     ", "日bcde")
    assert app.start().lines(Size(3, 1)) == ("cde",)
    with pytest.raises(ValueError):
        LogView([], limit=0)


def test_explicit_log_offset() -> None:
    app = App[int, int](
        initial=0, view=lambda _: LogView(["one", "two", "three"], height=1, offset=1), update=lambda n, _: Done(n)
    )
    assert app.start().lines(Size(10, 1)) == ("two  ",)
