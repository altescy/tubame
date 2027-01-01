from typing import Never

import pytest

from tubame.builtin.content import Spinner
from tubame.builtin.layout import Overlay, VStack
from tubame.builtin.widgets import Badge, Button, Column, ListView, Panel, Table, TextArea, TextField, Tree, TreeNode
from tubame.core import (
    App,
    ControlState,
    Done,
    FlexibleText,
    FocusGroup,
    Key,
    KeyCode,
    Mouse,
    Pressable,
    PressableRows,
    ScrollView,
    Size,
    Span,
    Text,
    View,
    none,
)
from tubame.core._app import state_key
from tubame.core._events import Emit
from tubame.core._view.core import view_key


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
    step = app.mouse(state, Mouse(23, 2), size=size)
    assert not isinstance(step, Done)
    next_state = step[0]
    assert next_state.focus == state.focus and next_state.model == items[::-1]
    assert next_state.lines(size)[1].startswith("› ghi")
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
    def card(control: ControlState) -> View[Never]:
        return VStack(
            Text("Open" if control.focused else "File"), FlexibleText(lambda w: (Span("-" * w),), natural_width=4)
        ).padding(1)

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
    assert app.mouse(state, Mouse(9, 3), size=size) == Done(42)


def test_standard_and_custom_rows_share_navigation_and_collision_rules() -> None:
    items = ("a", "b", "c")
    custom = FocusGroup(
        "custom",
        PressableRows(
            items, key=str, content=lambda s, control: Text(("› " if control.focused else "  ") + s), on_press=str
        ),
    )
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
        assert view_key(view, path, "\t")[0] == paths[(i + 1) % len(paths)]
        assert view_key(view, path, Key(KeyCode.TAB, shift=True))[0] == paths[i - 1]
        assert view_key(view, path, "\r")[1] == Emit(path[-1].upper())
        if path[-1] == "c":
            assert view_key(view, path, Key(KeyCode.DOWN))[0] == path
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
    assert state_key(last, "\t")[0] == ("root", "0", "go")
    assert state_key(last, Key(KeyCode.DOWN))[0] == last.focus
    opened = app.key(last, "x")
    assert not isinstance(opened, Done)
    dialog = opened[0]
    assert dialog.focus == ("dialog", "ok")
    assert state_key(dialog, "x") == (dialog.focus, None)
    closed = app.key(dialog, "\r")
    assert not isinstance(closed, Done)
    assert closed[0].focus == last.focus
    assert state_key(closed[0], Key(KeyCode.TAB, shift=True))[0] == ("root", "49", "rows", "6")


@pytest.mark.parametrize("boundary", tuple("\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029") + ("\r\n",))
def test_single_line_boundaries(boundary: str) -> None:
    value = "title" + boundary
    with pytest.raises(ValueError, match="single-line"):
        Button("a", value, on_press=1)
    with pytest.raises(ValueError, match="single-line"):
        TextField("a", value, on_change=str)
    with pytest.raises(ValueError, match="single-line"):
        Badge(value)
    with pytest.raises(ValueError, match="single-line"):
        Panel(Text("body"), title=value)
    with pytest.raises(ValueError, match="single-line"):
        Spinner(0, frames=("ok", value))


def test_empty_labels_and_lf_content() -> None:
    Badge("")
    Text("").border(title="")
    TextArea("a", "a\nb", on_change=str)
    with pytest.raises(ValueError):
        Spinner(0, frames=("",))


def test_passive_content_excludes_capture_and_bindings_even_without_messages() -> None:
    from tubame.builtin.content import Markdown

    text = Text("static")
    modal = FocusGroup("modal", text, modal=True)
    assert text.bold().scope("title").is_passive
    assert not modal.is_passive
    assert not text.bind(Key("x"), 1).is_passive
    assert not Button("b", "Button", on_press=1).is_passive
    with pytest.raises(ValueError, match="Pressable.*passive"):
        Pressable("bad", modal, on_press=1)
    with pytest.raises(ValueError, match="Markdown.*passive"):
        Markdown("", parser=lambda _: modal)
    with pytest.raises(ValueError, match="Markdown.*passive"):
        Markdown("```py\npass\n```", code_block=lambda _, __: modal)


def test_builder_validation_does_not_visit_hidden_rows() -> None:
    built: list[int] = []

    def body(item: int, control: ControlState) -> View[Never]:
        built.append(item)
        label = Text(str(item)).expand()
        return label if item != 9999 else FocusGroup("modal", label, modal=True)

    rows = PressableRows(range(10000), key=str, content=body, on_press=int)
    app = App[int, int](initial=0, view=lambda _: ScrollView(rows, height=2), update=lambda n, _: Done(n))
    state = app.start()
    assert not rows.is_passive and not built
    size = Size(12, 2)
    state.lines(size)
    assert built == [0, 1]
    with pytest.raises(ValueError, match="PressableRows.*9999.*passive"):
        state.focused("9999").lines(size)
    control = Pressable("single", lambda active: body(9999, active), on_press=1)
    with pytest.raises(ValueError, match="Pressable.*single.*passive"):
        App[int, int](initial=0, view=lambda _: control, update=lambda n, _: Done(n)).start().lines(size)


def test_mapped_never_does_not_erase_controls_at_runtime() -> None:
    def unreachable(msg: int) -> Never:
        raise AssertionError(msg)

    child = Button("inner", "Inner", on_press=1).map(unreachable)
    with pytest.raises(ValueError, match="Pressable.*outer.*passive"):
        Pressable("outer", child, on_press=2)
    with pytest.raises(ValueError, match="empty collection content must be passive"):
        ListView("list", [1], key=str, content=lambda _: Text("one"), on_select=int, empty=child)
    rows = ListView("list", [1], key=str, content=lambda _: child, on_select=int)
    table = Table("table", [1], key=str, columns=[Column[int]("Cell", lambda _: child)], on_select=int)
    for body in (rows, table):
        state = App[int, int](initial=0, view=lambda _, body=body: body, update=lambda m, _: Done(m)).start()
        with pytest.raises(ValueError, match="PressableRows.*1.*passive"):
            state.lines(Size(20, 3))
