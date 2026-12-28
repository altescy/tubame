from typing import Never

import pytest

from tubame import (
    App,
    Button,
    Column,
    Done,
    FlexibleText,
    FocusGroup,
    Key,
    KeyCode,
    ListView,
    Mouse,
    Overlay,
    Pressable,
    PressableRows,
    Size,
    Span,
    Table,
    Text,
    TextArea,
    TextField,
    Tree,
    TreeNode,
    View,
    VStack,
    none,
)
from tubame._events import Emit


def test_row_reorder_scrolling_and_click() -> None:
    items = ("abc", "def", "ghi")

    def view(data: tuple[str, ...]) -> View[str]:
        return Table(
            "t", data, columns=(Column[str]("Key", Text), Column[str]("Value", Text)), key=str, on_select=str, height=2
        )

    app = App[tuple[str, ...], str](initial=items, view=view, update=lambda data, msg: (tuple(reversed(data)), none()))
    state = app.start().focused("t", "ghi")
    size = Size(24, 3)
    header, first, last = state.lines(size)
    assert header.index("Value") == first.rindex("def") == last.rindex("ghi")
    assert state.hit_test(size, 23, 0) is None
    step = app.mouse(state, Mouse(23, 2), size)
    assert not isinstance(step, Done)
    next_state = step[0]
    assert next_state.focus == state.focus and next_state.model == items[::-1]
    assert next_state.lines(size)[1].startswith("> ghi")
    for width in range(1, 25):
        assert all(len(line) <= width for line in state.lines(Size(width, 4)))


def test_editor_scroll() -> None:
    app = App[str, str](
        initial="日\nb\ncd", view=lambda s: TextArea("n", s, on_change=str, height=2), update=lambda _, s: (s, none())
    )
    state = app.start()
    assert state.lines(Size(6, 2))[-1].startswith("cd_")
    for key in (Key(KeyCode.UP), Key(KeyCode.UP), "\r", "x", "\x7f"):
        step = app.key(state, key)
        assert not isinstance(step, Done)
        state = step[0]
    assert state.model == "日\n\nb\ncd"
    assert "_" in "".join(state.lines(Size(3, 1)))


def test_custom_card() -> None:
    def card(active: bool) -> View[Never]:
        return VStack(Text("Open" if active else "File"), FlexibleText(lambda w: (Span("-" * w),), 4)).padding(1)

    app = App[int, str](
        initial=0,
        view=lambda _: Pressable("a", card, on_press=42).scope("folder").map(str),
        update=lambda _, m: Done(int(m)),
    )
    state = app.start()
    size = Size(10, 4)
    assert "Open" in state.lines(size)[1]
    assert state.lines(size)[2] == " -------- "
    assert state.hit_test(size, 9, 3) == ("folder", "a")
    assert app.mouse(state, Mouse(9, 3), size) == Done(42)


def test_standard_and_custom_rows_share_navigation_and_collision_rules() -> None:
    items = ("a", "b", "c")
    custom = PressableRows(
        items, key=str, content=lambda s, active: Text(("> " if active else "  ") + s), on_press=str
    ).scope("custom", group=True)
    listing = ListView("list", items, key=str, content=Text, on_select=str, height=2)
    table = Table("table", items, columns=(Column[str]("ID", Text),), key=str, on_select=str, height=2)
    tree = Tree(
        "tree",
        (TreeNode(s, s, s) for s in items),
        expanded=frozenset(),
        on_select=str,
        on_toggle=lambda key, _: key,
        height=2,
    )
    view = VStack(listing, table, tree, custom).scope("panel").map(str.upper)
    paths = [("panel", group, item) for group in ("list", "table", "tree", "custom") for item in items]
    for i, path in enumerate(paths):
        assert view.dispatch(path, "\t")[0] == paths[(i + 1) % len(paths)]
        assert view.dispatch(path, Key(KeyCode.TAB, shift=True))[0] == paths[i - 1]
        assert view.dispatch(path, "\r")[1] == Emit(path[-1].upper())
        if path[-1] == "c":
            assert view.dispatch(path, Key(KeyCode.DOWN))[0] == path
    for component, name in ((listing, "list"), (table, "table"), (tree, "tree")):
        with pytest.raises(ValueError, match="duplicate control path"):
            VStack(component, Button("c", "duplicate", on_press="").scope(name))


def test_modal_restores_a_row_among_scoped_controls_and_bindings() -> None:
    def panel(i: int) -> View[bool]:
        rows = ListView("rows", range(8), key=str, content=lambda j: Text(str(j)), on_select=lambda _: True, height=2)
        controls = VStack(Button("go", "Open", on_press=True), TextField("q", "", on_change=bool), rows)
        return controls.bind(Key("x"), i == 49, priority=True).scope(str(i))

    base = VStack(*(panel(i) for i in range(50))).scope("root")
    modal = FocusGroup("dialog", Button("ok", "OK", on_press=False), modal=True)
    app = App[bool, bool](
        initial=False,
        view=lambda opened: Overlay(base, modal) if opened else base,
        update=lambda _, opened: (opened, none()),
    )
    last = app.start().focused("root", "49", "rows", "7")
    assert last.dispatch("\t")[0] == ("root", "0", "go")
    assert last.dispatch(Key(KeyCode.DOWN))[0] == last.focus
    opened = app.key(last, "x")
    assert not isinstance(opened, Done)
    dialog = opened[0]
    assert dialog.focus == ("dialog", "ok")
    assert dialog.dispatch("x") == (dialog.focus, None)
    closed = app.key(dialog, "\r")
    assert not isinstance(closed, Done)
    assert closed[0].focus == last.focus
    assert closed[0].dispatch(Key(KeyCode.TAB, shift=True))[0] == ("root", "49", "rows", "6")
