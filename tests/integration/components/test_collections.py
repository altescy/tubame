"""Model-owned marks, focus paths and empty collection bodies."""

from typing import Never

import pytest

from tubame import (
    App,
    Button,
    Column,
    Done,
    Key,
    KeyCode,
    ListView,
    Mouse,
    Size,
    Symbols,
    Table,
    Text,
    Theme,
    Tree,
    TreeNode,
    View,
    VStack,
    none,
)


def test_selection_survives_navigation_filtering_and_reorder() -> None:
    def view(items: tuple[str, ...]) -> View[str]:
        return Table(
            "rows",
            iter(items),
            columns=[Column[str]("Name", Text)],
            key=str,
            selected_keys=frozenset({"a", "c"}),
            on_select=str,
            height=3,
        )

    app = App[tuple[str, ...], str](
        initial=("a", "b", "c"),
        view=view,
        update=lambda m, item: (tuple(reversed(m)), none()),
        theme=Theme(symbols=Symbols.ascii(), control_gap=0),
    )
    size = Size(24, 4)
    state = app.start()
    assert state.lines(size)[1].startswith(">* a")
    moved = app.key(state, Key(KeyCode.DOWN))
    assert not isinstance(moved, Done)
    header, a, b, c = moved[0].lines(size)
    assert header.index("Name") == a.index("a") == b.index("b") == c.index("c") == 3
    assert a.startswith(" * a") and b.startswith(">  b") and c.startswith(" * c")
    clicked = app.mouse(moved[0], Mouse(1, 3), size=size)
    assert not isinstance(clicked, Done)
    assert clicked[0].focus == ("rows", "c")
    assert clicked[0].lines(size)[1].startswith(">* c")
    assert app.snapshot(("b",)).lines(size)[1].startswith(">  b")


def test_keys_are_captured_once_and_selection_does_not_force_projection() -> None:
    keys: list[int] = []
    built: list[int] = []

    def key(i: int) -> str:
        keys.append(i)
        return str(i)

    def label(i: int) -> View[Never]:
        built.append(i)
        return Text(str(i))

    rows = ListView(
        "rows",
        iter(range(10000)),
        key=key,
        content=label,
        on_select=int,
        selected_keys=frozenset({"9999", "1"}),
        height=3,
    )
    app = App[int, int](initial=0, view=lambda _: rows, update=lambda _, i: Done(i))
    state = app.start()
    assert not built
    assert state.lines(Size(20, 3))[1].startswith("  ✓ 1")
    assert set(built) == {0, 1, 2}
    assert app.key(state.focused("rows", "9999"), "\r") == Done(9999)
    assert keys == list(range(10000))


def test_disclosure_hides_marks_without_changing_selection() -> None:
    def view(opened: bool) -> View[bool]:
        return Tree(
            "tree",
            [TreeNode("p", "parent", False, (TreeNode("x", "child", False),))],
            expanded=frozenset({"p"}) if opened else frozenset(),
            on_toggle=lambda _, value: value,
            on_select=bool,
            selected_keys=frozenset({"x"}),
            symbols=Symbols(marked="+"),
        )

    app = App[bool, bool](initial=False, view=view, update=lambda _, value: (value, none()))
    state = app.start()
    for expected in (True, False, True):
        step = app.key(state, " ")
        assert not isinstance(step, Done)
        state = step[0]
        assert state.focus == ("tree", "p")
        assert ("+" in "".join(state.lines(Size(30, 3)))) == expected


def test_empty_placeholders_are_passive_and_preserve_header_and_height() -> None:
    items: tuple[str, ...] = ()
    nodes: tuple[TreeNode[str], ...] = ()
    body = VStack(
        ListView("l", items, key=str, content=Text, on_select=str, empty=Text("list\nhidden"), height=1),
        Table("t", items, key=str, columns=(Column[str]("Name", Text),), on_select=str, empty=Text("table")),
        Tree("tr", nodes, expanded=frozenset(), on_toggle=lambda k, _: k, on_select=str, empty=Text("tree")),
        Button("clear", "Clear", on_press="clear"),
    )
    state = App[int, str](initial=0, view=lambda _: body, update=lambda m, _: Done(m)).start()
    assert list(state.focus_paths()) == [("clear",)]
    size = Size(20, 6)
    assert [line.strip() for line in state.lines(size)[:4]] == ["list", "Name", "table", "tree"]
    assert all(state.hit_test(size, 0, y) is None for y in range(4))


def test_marks_must_be_narrow() -> None:
    with pytest.raises(ValueError, match="marked"):
        Symbols(marked="日")
