from typing import Never, assert_type

import pytest

from tubame.core import (
    ControlState,
    EditableText,
    FocusGroup,
    Group,
    Key,
    KeyCode,
    Mouse,
    Pressable,
    PressableRows,
    ScrollView,
    Size,
    Text,
    View,
)
from tubame.core._events import Emit
from tubame.core._render.paint import layout
from tubame.core._view.core import project, routes_of, view_key
from tubame.core.layout import Stack


def test_editing() -> None:
    b = EditableText("name", "E", on_change=str)
    assert view_key(b, ("name",), " ") == (("name",), Emit("E "))
    assert view_key(b, ("name",), "\x7f") == (("name",), Emit(""))
    assert view_key(b, ("name",), "\r")[1] is None


def test_invalid_controls() -> None:
    with pytest.raises(ValueError):
        Pressable("", Text("X"), on_press=None)
    with pytest.raises(ValueError):
        EditableText("q", "a\nb", on_change=str)


def test_pressable_rows_register_keys_and_defer_visuals() -> None:
    seen: list[int] = []
    built: list[tuple[int, bool]] = []
    activated: list[int] = []

    def key(i: int) -> str:
        seen.append(i)
        return str(i)

    def display(i: int, control: ControlState) -> View[Never]:
        built.append((i, control.focused))
        return Text(str(i)).expand()

    def press(i: int) -> int:
        activated.append(i)
        return i

    rows = PressableRows(iter(range(10000)), key=key, content=display, on_press=press)
    assert_type(rows, View[int])
    assert seen == list(range(10000))
    assert not built and not activated
    view = ScrollView(FocusGroup("rows", rows).scope("page").map(str), height=3)
    assert_type(view, View[str])
    last = ("page", "rows", "9999")
    assert view_key(view, last, "\t")[0] == ("page", "rows", "0")
    assert view_key(view, last, "\r")[1] == Emit("9999")
    assert not built and activated == [9999]
    tree = project(view, last)
    assert tree.selected == (0, 9999)
    assert not built
    layout(tree, Size(20, 3))
    assert built == [(9997, False), (9998, False), (9999, True)]
    assert len(seen) == 10000


def test_pressable_rows_empty_and_duplicate_keys() -> None:
    def build(items: tuple[str, ...]) -> View[str]:
        return PressableRows(items, key=str, content=lambda s, _: Text(s), on_press=str)

    assert routes_of(build(())).resolve(None) is None
    empty: View[str] = Group(
        Stack("y"),
    )
    assert project(build(()), None) == project(empty, None)
    assert view_key(build(("x",)), ("x",), "\t")[0] == ("x",)
    with pytest.raises(ValueError, match="nonempty"):
        build(("",))
    with pytest.raises(ValueError, match="duplicate"):
        build(("x", "y", "x"))
    with pytest.raises(ValueError, match="duplicate"):
        Group(Stack("y"), build(("x", "y")), Pressable("y", Text("overlap"), on_press=""))
    assert view_key(Group(Stack("y"), build(("x",)).scope("a"), build(("x",)).scope("b")), ("a", "x"), "\t")[0] == (
        "b",
        "x",
    )


def test_row_bindings_override_activation_and_bubble_unmatched_keys() -> None:
    calls: list[str] = []
    right = Key(KeyCode.RIGHT)

    def bindings(item: str) -> dict[Key, str | None]:
        calls.append(item)
        return {Key(" "): None, right: "open"} if item == "branch" else {}

    rows = PressableRows(("branch", "leaf"), key=str, content=lambda s, _: Text(s), on_press=str, bindings=bindings)
    assert_type(rows, View[str | None])
    view = rows.bind(right, "outer").bind(Key("!"), "capture", priority=True)
    branch, leaf = ("branch",), ("leaf",)
    project(view, branch)
    assert view_key(view, branch, "!")[1] == Emit("capture")
    assert routes_of(view).dispatch(branch, Mouse(0, 0), None)[1].message == Emit("branch")
    assert not calls
    assert view_key(view, branch, " ")[1] == Emit(None)
    assert view_key(view, branch, right)[1] == Emit("open")
    assert view_key(view, leaf, right)[1] == Emit("outer")
    assert view_key(view, leaf, " ")[1] == Emit("leaf")
    assert calls == ["branch", "branch", "leaf", "leaf"]
    assert view_key(view.bind(right, "forced", priority=True), branch, right)[1] == Emit("forced")
    assert view_key(rows.map(repr), branch, " ")[1] == Emit("None")
