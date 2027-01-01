"""Pointer scrolling is independent of focus, selection and activation."""

from typing import Never

import pytest

from tubame.builtin.layout import HStack, Overlay, VStack, ZStack
from tubame.builtin.widgets import Button, Column, Dialog, ListView, Table, TextArea, Tree, TreeNode
from tubame.core import (
    App,
    Color,
    ControlState,
    Done,
    FocusGroup,
    FullScreen,
    Key,
    KeyCode,
    LazyVStack,
    LogView,
    Mouse,
    MouseButton,
    PressableRows,
    ScrollView,
    Size,
    State,
    Step,
    Text,
    View,
    none,
    request_focus,
    request_scroll,
)
from tubame.core._app import Renderer

DOWN = MouseButton.WHEEL_DOWN
UP = MouseButton.WHEEL_UP


def ongoing[S, M](step: Step[S, M]) -> State[S, M]:
    assert not isinstance(step, Done)
    return step[0]


def test_collections_do_not_escape_at_edges() -> None:
    items = range(10)

    def label(i: int) -> View[Never]:
        return Text(f"row {i}")

    views: tuple[View[int], ...] = (
        ListView("list", items, key=str, content=label, on_select=int, height=3),
        Table("list", items, key=str, columns=(Column[int]("Header", label),), on_select=int, height=3),
        Tree(
            "list",
            (TreeNode(str(i), f"row {i}", i) for i in items),
            expanded=frozenset(),
            on_toggle=lambda _key, _opened: 0,
            on_select=int,
            height=3,
        ),
        ScrollView(PressableRows(items, key=str, content=lambda i, _: label(i).expand(), on_press=int), height=3).scope(
            "list"
        ),
    )
    size = Size(24, 6)
    for body in views:
        content = VStack(body, Button("other", "Other", on_press=-1))
        app = App[int, int](initial=0, view=lambda _, content=content: content, update=lambda _, i: Done(i))
        start = app.start()
        state = start
        y = int("Header" in start.lines(size)[0])
        for i in (3, 6, 7, 7):
            state = ongoing(app.mouse(state, Mouse(1, y, DOWN), size=size))
            assert state.focus == ("list", "0")
            assert state.hit_test(size, 1, y) == ("list", str(i))
            if y:
                assert state.lines(size)[0] == start.lines(size)[0]
        assert app.mouse(state, Mouse(1, y), size=size) == Done(7)
        move = ongoing(app.key(state, Key(KeyCode.DOWN), size=size))
        assert move.focus == ("list", "1")
        assert move.hit_test(size, 1, y) == move.focus
        assert start.hit_test(size, 1, y) == start.focus


def test_passive_siblings_and_nested_boundary() -> None:
    text = Text("\n".join(map(str, range(8)))).expand()
    left = ScrollView(VStack(ScrollView(text, height=3), Text("end")), height=3)
    right = ScrollView(text, height=3)
    app = App[int, Never](
        initial=0, view=lambda _: HStack(left.frame(width=6), right.frame(width=6)), update=lambda m, _: Done(m)
    )
    size = Size(12, 3)
    state = app.start()
    for expected in ("3", "5", "6", "6"):
        state = ongoing(app.mouse(state, Mouse(1, 1, DOWN), size=size))
        assert state.focus is None
        assert state.lines(size)[0] == expected + "     0     "
    assert "end" in state.lines(size)[2]
    state = ongoing(app.mouse(state, Mouse(7, 1, DOWN), size=size))
    assert state.lines(size)[0] == "6     3     "


def test_tail_pauses_during_reading_then_resumes() -> None:
    app = App[int, int](
        initial=8, view=lambda m: LogView(map(str, range(m)), height=3), update=lambda _, n: (n, none())
    )
    size = Size(10, 3)
    state = ongoing(app.mouse(app.start(), Mouse(0, 0, UP), size=size))
    assert state.lines(size)[0].strip() == "2"
    state = ongoing(app.send(state, 9))
    assert state.lines(size)[0].strip() == "2"
    for _ in range(2):
        state = ongoing(app.mouse(state, Mouse(0, 1, DOWN), size=size))
    assert ongoing(app.send(state, 10)).lines(size)[-1].strip() == "9"


def test_editor_keeps_selection_and_caret() -> None:
    app = App[str, str](
        initial="0\n1\n2\n3\n4\n5\n6",
        view=lambda m: TextArea("a", m, on_change=str, height=3),
        update=lambda _, m: (m, none()),
    )
    size = Size(12, 3)
    start = ongoing(app.key(app.start(), Key(KeyCode.LEFT, shift=True), size=size))
    state = ongoing(app.mouse(start, Mouse(1, 0, UP), size=size))
    assert state.selection == start.selection and state.selection is not None
    assert state.cursor == start.cursor and state.focus == start.focus
    assert state.lines(size) != start.lines(size)
    edited = ongoing(app.key(state, "!", size=size))
    assert edited.model.endswith("!") and "!" in edited.lines(size)[-1]


def test_overlay_and_modal_block_background() -> None:
    base = ScrollView(Text("a\nb\nc\nd\ne").expand(), height=4).scope("body")
    size = Size(24, 4)
    modal = ZStack(base, Dialog("dialog", Text("ok"), title="Test", on_dismiss=1))
    for content, x, y in ((Overlay(base, Text("X").background(Color.red)), 11, 1), (modal, 0, 0)):
        app = App[int, int](initial=0, view=lambda _, content=content: content, update=lambda m, _: Done(m))
        start = app.start()
        assert ongoing(app.mouse(start, Mouse(x, y, DOWN), size=size)) == start


def test_modal_owns_scroll_input_even_with_shared_scope_prefix() -> None:
    size = Size(24, 6)
    background = ScrollView(Text("0\n1\n2\n3\n4"), height=2).scope("dlg")
    modal = FocusGroup("dlg", Text("modal"), modal=True)
    app = App[int, int](
        initial=0, view=lambda _: VStack(background, modal), update=lambda m, _: (m, request_scroll("dlg", by=1))
    )
    state = app.start()
    assert ongoing(app.key(state, KeyCode.PAGE_DOWN, size=size)).lines(size) == state.lines(size)
    assert ongoing(app.mouse(state, Mouse(0, 0, DOWN), size=size)).lines(size) == state.lines(size)
    assert ongoing(app.send(state, 1, size=size)).lines(size) == state.lines(size)


def test_only_innermost_modal_pane_can_scroll() -> None:
    size = Size(12, 6)
    pane = ScrollView(Text("0\n1\n2\n3\n4"), height=2)
    inner = FocusGroup("inner", pane, modal=True)
    outer = FocusGroup("outer", VStack(pane.scope("other"), inner), modal=True)
    app = App[int, int](
        initial=0, view=lambda _: outer, update=lambda m, _: (m, request_scroll("outer", "inner", by=2))
    )
    state = app.start()
    expected = ongoing(app.key(state, KeyCode.PAGE_DOWN, size=size)).lines(size)
    assert expected == ("0", "1", "2", "3")
    assert ongoing(app.send(state, 1, size=size)).lines(size) == expected
    assert ongoing(app.mouse(state, Mouse(0, 2, DOWN), size=size)).lines(size) == ("0", "1", "3", "4")


def test_lazy_passive_rows_wrap_and_reuse() -> None:
    calls: list[int] = []

    def row(i: int) -> View[Never]:
        calls.append(i)
        return Text(f"{i:05} xyz").expand()

    app = App[int, int](
        initial=0,
        view=lambda _: ScrollView(LazyVStack(10000, content=row), height=5).scope("doc"),
        update=lambda m, n: (m, request_scroll("doc", by=n)),
    )
    state = app.start()
    size = Size(6, 5)
    renderer = Renderer()
    for i in range(1, 31):
        calls.clear()
        state = ongoing(app.mouse(state, Mouse(0, 2, DOWN), size=size))
        assert not tuple(state.focus_paths())
        assert state.lines(size)[0].strip() == ("xyz" if i % 2 else f"{3 * i // 2:05}")
        assert renderer.render(state, FullScreen(), 6, 5)[1] == state.cells(size, fill=True)
        assert len(calls) < 60
    page = ongoing(app.key(state, Key(KeyCode.PAGE_UP), size=size))
    assert page.lines(size) == ongoing(app.send(state, -5, size=size)).lines(size)
    assert page.lines(size)[0].strip() == "xyz"


def test_keyed_window_stays_bounded_after_leaving_focus() -> None:
    calls: list[int] = []

    def row(i: int, control: ControlState) -> View[Never]:
        calls.append(i)
        return Text(str(i)).expand().bold(control.focused)

    rows = PressableRows(range(10000), key=str, content=row, on_press=int)
    app = App[int, int](
        initial=0,
        view=lambda _: ScrollView(rows, height=5).scope("rows"),
        update=lambda m, _: (m, request_focus("rows", "0")),
    )
    state = app.start()
    size = Size(8, 5)
    for i in range(1, 50):
        calls.clear()
        state = ongoing(app.mouse(state, Mouse(0, 0, DOWN), size=size))
        assert state.hit_test(size, 0, 0) == ("rows", str(3 * i))
        assert len(calls) < 40
    assert ongoing(app.send(state, 0, size=size)).hit_test(size, 0, 0) == state.focus


def test_lazy_validation() -> None:
    with pytest.raises(ValueError, match="negative"):
        LazyVStack(-1, content=lambda _: Text("bad"))


def test_root_refits_and_manual_navigation_does_not_change_focus() -> None:
    app = App[int, int](
        initial=0,
        view=lambda _: ScrollView(Text("0\n1\n2\n3\n4\n5").expand(), height=20).scope("lines"),
        update=lambda m, i: (m, request_scroll("lines", by=i)),
    )
    size = Size(8, 2)
    state = ongoing(app.mouse(app.start(), Mouse(0, 0, DOWN), size=size))
    assert state.lines(size)[0].strip() == "3"
    assert ongoing(app.send(state, 1, size=size)).lines(size)[1].strip() == "5"


def test_zero_height_still_probes_width_without_building_all_rows() -> None:
    built: list[int] = []

    def row(i: int) -> View[Never]:
        built.append(i)
        return Text(str(i)).expand()

    body = ScrollView(LazyVStack(1000, content=row), height=512)
    app = App[int, int](initial=0, view=lambda _: body, update=lambda m, _: Done(m))
    assert app.start().lines(Size(20, 0)) == ()
    assert built == [0]


def test_keyed_and_lazy_wheels_match_wrapped_document() -> None:
    items = tuple(f"{i:03} " + "日" * (i % 6) for i in range(58))
    size = Size(8, 5)

    def row(i: int) -> View[Never]:
        return Text(items[i]).expand()

    left = ScrollView(LazyVStack(len(items), content=row), height=5)
    right = ScrollView(PressableRows(range(len(items)), key=str, content=lambda i, _: row(i), on_press=int), height=5)
    independent = ScrollView(
        PressableRows(range(len(items)), key=str, content=lambda i, _: row(i), on_press=int),
        height=512,
        follow_focus=False,
    )
    views: tuple[View[int], ...] = (left, right, independent)
    document = App[int, int](
        initial=0, view=lambda _: VStack(*(row(i) for i in range(len(items)))), update=lambda m, _: Done(m)
    )
    lines = document.start().lines(Size(8, 300))
    for body in views:
        app = App[int, int](initial=0, view=lambda _, body=body: body, update=lambda m, _: Done(m))
        state = app.start()
        top = 0
        for button in [DOWN] * 46 + [UP] * 46:
            state = ongoing(app.mouse(state, Mouse(0, 2, button), size=size))
            top = max(0, min(len(lines) - 5, top + (3 if button == DOWN else -3)))
            assert state.lines(size) == lines[top : top + 5]


def test_edge_commands_skip_unnecessary_keyed_rows() -> None:
    built: list[int] = []

    def row(i: int, _: ControlState) -> View[Never]:
        built.append(i)
        return Text(str(i)).expand()

    content = ScrollView(PressableRows(range(10000), key=str, content=row, on_press=int), height=5).scope("items")
    app = App[int, int](
        initial=0, view=lambda _: content, update=lambda m, n: (m, request_scroll("items", by="end" if n else "start"))
    )
    size = Size(8, 5)
    end = ongoing(app.send(app.start(), 1, size=size))
    assert end.hit_test(size, 0, 4) == ("items", "9999")
    assert ongoing(app.send(end, 0, size=size)).hit_test(size, 0, 0) == end.focus
    assert len(built) <= 10


def test_scoped_manual_origin_survives_modal_resize_and_updates() -> None:
    def view(opened: bool) -> View[int]:
        base = ScrollView(LazyVStack(200, content=lambda i: Text(f"{i:03} abc").expand()), height=4).scope("doc")
        if opened:
            return ZStack(base, Dialog("help", Text("help"), title="Help", on_dismiss=0))
        return base

    app = App[bool, int](initial=False, view=view, update=lambda _, n: (bool(n), none()))
    size = Size(12, 4)
    state = ongoing(app.mouse(app.start(), Mouse(2, 1, DOWN), size=size))
    opened = ongoing(app.send(state, 1))
    blocked = ongoing(app.mouse(opened, Mouse(0, 0, DOWN), size=size))
    restored = ongoing(app.send(blocked, 0))
    assert restored.lines(size) == state.lines(size)
    assert restored.lines(Size(5, 4))[0].startswith("003")
    assert restored.lines(Size(5, 4))[1].strip() == "bc"


def test_manual_pane_keeps_other_editor_selection() -> None:
    def view(m: str) -> View[str]:
        return VStack(TextArea("edit", m, height=2, on_change=str), ScrollView(Text("1\n2\n3\n4"), height=2))

    app = App[str, str](initial="hello", view=view, update=lambda _, m: (m, none()))
    size = Size(12, 4)
    state = ongoing(app.key(app.start(), Key(KeyCode.LEFT, shift=True), size=size))
    moved = ongoing(app.mouse(state, Mouse(0, 2, DOWN), size=size))
    assert moved.selection == state.selection == (4, 5)
    assert moved.focus == state.focus == ("edit",)
    assert moved.lines(size)[2].strip() == "3"
    assert ongoing(app.key(moved, "!", size=size)).lines(size)[2].strip() == "3"


def test_manual_pane_with_empty_rows_has_exact_fallback() -> None:
    def row(i: int) -> View[Never]:
        return Text(str(i)).expand().frame(height=int(i % 2 == 0))

    content = ScrollView(LazyVStack(50, content=row), height=4)
    app = App[int, Never](initial=0, view=lambda _: content, update=lambda m, _: Done(m))
    size = Size(12, 4)
    moved = ongoing(app.mouse(app.start(), Mouse(1, 0, DOWN), size=size))
    assert [line.strip() for line in moved.lines(size)] == ["6", "8", "10", "12"]


def test_table_restores_clicked_row_and_window_after_modal() -> None:
    def view(detail: int | None) -> View[int | None]:
        table = Table(
            "rows",
            range(10000),
            key=str,
            columns=(Column[int]("ID", lambda i: Text(f"{i:05}")),),
            on_select=int,
            height=8,
        )
        if detail is None:
            return table
        return ZStack(table, Dialog("detail", Text(str(detail)), title="Record", on_dismiss=None))

    app = App[int | None, int | None](initial=None, view=view, update=lambda _, n: (n, none()))
    state = app.start().focused("rows", "249")
    size = Size(77, 12)
    for event, selected, top in (
        (Mouse(3, 3), None, 242),
        ("\x1b", 244, 242),
        (Key(KeyCode.UP), 243, 242),
        (Key(KeyCode.UP), 242, 242),
        (Key(KeyCode.UP), 241, 241),
        (Key(KeyCode.DOWN), 242, 241),
        (Mouse(3, 8), None, 241),
        ("\x1b", 248, 241),
        (Key(KeyCode.DOWN), 249, 242),
    ):
        step = app.mouse(state, event, size=size) if isinstance(event, Mouse) else app.key(state, event, size=size)
        state = ongoing(step)
        lines = state.lines(size)
        assert [int(row[2:7]) for row in lines[1:9]] == list(range(top, top + 8))
        if selected is not None:
            assert state.focus == ("rows", str(selected))
            assert state.hit_test(size, 3, 1 + selected - top) == state.focus
