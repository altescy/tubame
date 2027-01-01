from typing import Never

import pytest

from tubame.builtin.layout import Overlay, VStack
from tubame.builtin.widgets import Button, TextArea, TextField
from tubame.core import (
    App,
    Color,
    ControlState,
    Done,
    FocusGroup,
    Key,
    KeyCode,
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
)


def ongoing[S, M](step: Step[S, M]) -> State[S, M]:
    assert not isinstance(step, Done)
    return step[0]


def test_text_edit_and_visible_caret() -> None:
    app = App[str, str](
        initial="日本", view=lambda s: TextField("q", s, on_change=str), update=lambda _, s: (s, none())
    )
    state = app.start()
    assert "_" in state.lines(Size(3, 1))[0]
    for key in (Key(KeyCode.LEFT), "a", Key(KeyCode.DELETE), Key(KeyCode.HOME), "b"):
        state = ongoing(app.key(state, key))
    assert state.model == "b日a"
    assert state.lines(Size(20, 1)) == ("› b日a",)
    assert state.cells(Size(20, 1))[0][3].style.reverse
    state = ongoing(app.key(state, Key(KeyCode.END)))
    assert ongoing(app.key(state, "\x7f")).model == "b日"


def test_requested_focus_and_modal_restore() -> None:
    def view(m: int) -> View[int]:
        base = VStack(Button("a", "A", on_press=1), Button("b", "B", on_press=2))
        if m != 2:
            return base
        return Overlay(base, FocusGroup("dialog", Button("cancel", "Back", on_press=0), modal=True))

    app = App[int, int](initial=0, view=view, update=lambda _, m: (m, request_focus("b") if m == 1 else none()))
    state = ongoing(app.key(app.start(), "\r"))
    assert state.focus == ("b",)
    assert ongoing(app.send(state.focused("a"), 1)).focus == ("b",)
    modal = ongoing(app.key(state, "\r"))
    assert modal.focus == ("dialog", "cancel")
    with pytest.raises(ValueError):
        modal.focused("a")
    assert ongoing(app.key(modal, "\r")).focus == ("b",)


def test_nested_scroll_hit_and_mapping() -> None:
    entries = VStack(*(Button(str(i), f"日{i}", on_press=i) for i in range(6)))
    content = ScrollView(VStack(Text("Title"), ScrollView(entries, height=3)), height=2).scope("inner").map(str)
    app = App[int, str](initial=0, view=lambda _: content, update=lambda _, s: Done(int(s)))
    state = app.start().focused("inner", "5")
    size = Size(12, 2)
    assert state.lines(size) == ("  日4  ", "› 日5  ")
    assert state.hit_test(size, 4, 1) == ("inner", "5")
    assert state.hit_test(size, 0, 2) is None
    assert app.mouse(state, Mouse(3, 0), size=size) == Done(4)
    prev = ongoing(app.mouse(state, Mouse(3, 0, MouseButton.WHEEL_UP), size=size))
    assert prev.focus == state.focus
    assert prev.hit_test(size, 4, 0) == ("inner", "1")
    assert state.focus == ("inner", "5")


def test_hit_through_transparent_padding_only() -> None:
    def state(top: View[int]) -> State[int, int]:
        return App[int, int](
            initial=0, view=lambda _: Overlay(Button("a", "12345", on_press=0), top), update=lambda _, n: Done(n)
        ).start()

    size = Size(15, 3)
    label = Text("X").frame(width=7)
    assert state(label).hit_test(size, 2, 0) == ("a",)
    assert state(label.background(Color.red)).hit_test(size, 2, 0) is None
    assert state(Text(" ")).hit_test(size, 4, 0) is None
    assert state(Button("b", "B", on_press=1)).hit_test(size, 4, 0) == ("b",)
    assert state(Text("")).hit_test(size, -1, 1) is None


def test_scroll_offset_and_bounds() -> None:
    pane = ScrollView(Text("a\nb\nc"), height=2, offset=42)
    app = App[int, int](initial=0, view=lambda _: pane, update=lambda _, m: Done(m))
    assert app.start().lines(Size(10, 5)) == ("b", "c")
    with pytest.raises(ValueError):
        ScrollView(Text(""), height=0)
    with pytest.raises(ValueError):
        ScrollView(Text(""), height=1, offset=-1)


def test_wheel_binding_uses_hovered_path() -> None:
    view = VStack(Button("a", "A", on_press=1), Button("b", "B", on_press=2).bind(MouseButton.WHEEL_UP, 3))
    app = App[int, int](initial=0, view=lambda _: view, update=lambda _, m: Done(m))
    assert app.mouse(app.start(), Mouse(0, 1, MouseButton.WHEEL_UP), size=Size(12, 2)) == Done(3)


def test_modal_blocks_background_input_and_shortcuts() -> None:
    base = Button("outside", "Do not activate", on_press=1).bind(Key("q"), 2)
    dialog = FocusGroup("modal", Button("ok", "OK", on_press=3), modal=True)
    app = App[int, int](initial=0, view=lambda _: Overlay(base, dialog), update=lambda _, m: Done(m))
    state = app.start()
    assert state.hit_test(Size(22, 2), 0, 0) is None
    assert ongoing(app.key(state, "q")) == state
    assert app.key(state, "\r") == Done(3)


def test_reused_scopes_hit_only_visible_wide_cells() -> None:
    button = Button("ok", "日", on_press=1)
    app = App[int, int](
        initial=0, view=lambda _: VStack(button.scope("top"), button.scope("bottom")), update=lambda _, m: Done(m)
    )
    state = app.start()
    assert state.hit_test(Size(7, 2), 4, 0) == ("top", "ok")
    assert state.hit_test(Size(7, 2), 4, 1) == ("bottom", "ok")
    assert state.focused("bottom", "ok").hit_test(Size(7, 1), 4, 0) == ("bottom", "ok")


def test_modal_stack_replacement_and_multiple_pop() -> None:
    def pair() -> View[int]:
        return VStack(Button("a", "First", on_press=0), Button("b", "Last", on_press=1))

    def view(depth: int) -> View[int]:
        layers = [pair()]
        if depth:
            layers.append(FocusGroup("outer", pair(), modal=True))
        if depth > 1:
            layers.append(FocusGroup("inner" if depth == 2 else "other", pair(), modal=True))
        return VStack(*layers).map(int).scope("host")

    app = App[int, int](initial=0, view=view, update=lambda _, n: (n, none()))
    base = app.start().focused("host", "b")
    outer = ongoing(app.send(base, 1)).focused("host", "outer", "b")
    inner = ongoing(app.send(outer, 2))
    assert inner.focus == ("host", "inner", "a")
    other = ongoing(app.send(inner, 3))
    assert other.focus == ("host", "other", "a")
    assert ongoing(app.send(other, 1)).focus == outer.focus
    assert ongoing(app.send(inner, 0)).focus == base.focus
    assert ongoing(app.send(ongoing(app.send(inner, 1)), 0)).focus == base.focus
    with pytest.raises(ValueError, match="duplicate modal"):
        VStack(FocusGroup("x", Text("one"), modal=True), FocusGroup("x", Text("two"), modal=True))


def test_nested_empty_modal_and_request_order() -> None:
    def view(depth: int) -> View[int]:
        group = VStack(Button("x", "X", on_press=1), Button("y", "Y", on_press=2))
        if depth == 2:
            group = VStack(group, FocusGroup("empty", Text("Wait"), modal=True))
        return FocusGroup("panel", group, modal=True)

    app = App[int, int](
        initial=1, view=view, update=lambda _, n: (abs(n), request_focus("panel", "x") if n < 0 else none())
    )
    waiting = ongoing(app.send(app.start().focused("panel", "y"), 2))
    assert waiting.focus is None
    assert ongoing(app.send(waiting, 1)).focus == ("panel", "y")
    assert ongoing(app.send(waiting, -1)).focus == ("panel", "x")


def test_disabled_input_and_fallback() -> None:
    def view(disabled: bool) -> View[str]:
        item = Button("b", "B", on_press="b").bind(Key("!"), "shortcut", priority=True).disabled(disabled)
        return VStack(Button("a", "A", on_press="a"), item, Button("c", "C", on_press="c"))

    app = App[bool, str](initial=False, view=view, update=lambda _, msg: (True, request_focus("b")))
    b = app.start().focused("b")
    state = ongoing(app.send(b, "disable"))
    assert state.focus == ("a",)
    assert state.cells(Size(20, 3))[1][0].style.dim
    assert ongoing(app.key(state, "\t")).focus == ("c",)
    assert ongoing(app.key(state, Key(KeyCode.DOWN))).focus == ("c",)
    with pytest.raises(ValueError):
        state.focused("b")
    for button in MouseButton:
        assert ongoing(app.mouse(state, Mouse(2, 1, button), size=Size(20, 3))) is state
    blocked = App[int, str](
        initial=0,
        view=lambda _: Overlay(Button("x", "Base", on_press="base"), Button("x", "Off", on_press="off").disabled()),
        update=lambda n, _: Done(n),
    )
    assert blocked.start().hit_test(Size(16, 2), 3, 0) is None


def test_editor_pointer_and_visual_navigation() -> None:
    app = App[str, str](
        initial="abcdefghijk",
        view=lambda s: TextArea("n", s, on_change=str, height=2).scope("doc").map(str).padding(),
        update=lambda _, s: (s, none()),
    )
    size = Size(8, 4)
    end = app.start()
    assert ongoing(app.key(end, Key(KeyCode.UP))).cursor == 11
    up = ongoing(app.key(end, Key(KeyCode.UP), size=size))
    assert up.cursor == 5
    assert ongoing(app.key(up, Key(KeyCode.DOWN), size=size)).cursor == 11
    clicked = ongoing(app.mouse(end, Mouse(1, 1), size=size))
    assert clicked.cursor == 4
    assert ongoing(app.key(clicked, "!")).model == "abcd!efghijk"
    assert ongoing(app.mouse(end, Mouse(1, 1, MouseButton.RIGHT), size=size)).cursor is None
    field = App[str, str](
        initial="日e\u0301b",
        view=lambda s: VStack(Button("a", "OK", on_press=""), TextField("q", s, on_change=str, label="Q:")),
        update=lambda _, s: (s, none()),
    )
    for x, expected in ((1, 0), (4, 0), (5, 0), (6, 1), (7, 3), (8, 4)):
        state = ongoing(field.mouse(field.start(), Mouse(x, 1), size=Size(20, 3)))
        assert state.focus == ("q",) and state.cursor == expected


def test_disabled_shortcuts_and_large_collection() -> None:
    calls: list[int] = []

    def row(i: int, control: ControlState) -> View[Never]:
        assert not control.focused
        calls.append(i)
        return Text(str(i)).expand()

    def view(_: int) -> View[int]:
        rows = PressableRows(range(10000), key=str, content=row, on_press=int)
        return ScrollView(rows.bind(Key("!"), 99, priority=True).disabled(), height=3)

    app = App[int, int](initial=0, view=view, update=lambda _, n: Done(n))
    state = app.start()
    assert state.focus is None
    assert ongoing(app.key(state, "!")) == state
    assert state.hit_test(Size(12, 3), 0, 1) is None
    assert calls == [0, 1, 2]


def test_key_priority_before_visual_motion() -> None:
    up = Key(KeyCode.UP)
    app = App[str, str](
        initial="abcdefghijk",
        view=lambda s: TextArea("q", s, on_change=str).bind(up, "shortcut", priority=True),
        update=lambda _, s: Done(s),
    )
    assert app.key(app.start(), up, size=Size(5, 2)) == Done("shortcut")


def test_inactive_editor_preserves_scroll_without_intercepting_arrows() -> None:
    def view(model: str) -> View[str]:
        return VStack(
            TextArea("first", model, on_change=str, height=2), TextArea("last", model, on_change=str, height=2)
        )

    app = App[str, str](initial="abcdefghijklmno", view=view, update=lambda _, m: (m, none()))
    size = Size(6, 4)
    last = ongoing(app.key(app.start(), "\t"))
    first = ongoing(app.key(last, "\t"))
    assert first.lines(size)[:2] == first.lines(size)[2:]
    up = ongoing(app.key(first, Key(KeyCode.UP), size=size))
    again = ongoing(app.key(up, "\t"))
    assert again.lines(size)[0][2:] == up.lines(size)[0][2:]
    assert again.lines(size)[1] == up.lines(size)[1]
    assert again.cursor is None
    assert ongoing(app.key(again, Key(KeyCode.UP), size=size)).cursor == 9


def test_editor_keeps_visible_lines_when_moving_up() -> None:
    app = App[str, str](
        initial="A\nB\nC\nD\nE",
        view=lambda m: TextArea("body", m, on_change=str, height=3),
        update=lambda _, v: (v, none()),
    )
    size = Size(10, 3)
    current = app.start()
    for code, expected in [(KeyCode.UP, "CDE"), (KeyCode.UP, "CDE"), (KeyCode.UP, "BCD"), (KeyCode.DOWN, "BCD")]:
        current = ongoing(app.key(current, Key(code), size=size))
        assert "".join(line.strip("_ ") for line in current.lines(size)) == expected


@pytest.mark.parametrize("sized", [False, True])
def test_scoped_viewports_keep_independent_history_when_rows_move(sized: bool) -> None:
    def pane(name: str, items: list[int]) -> View[int]:
        rows = PressableRows(items, key=str, content=lambda i, _: Text(str(i)).expand(), on_press=int)
        return ScrollView(rows, height=2).scope(name)

    def view(moved: bool) -> View[int]:
        return VStack(
            pane("b", [*range(6, 12), *([5] if moved else [])]),
            pane("a", list(range(5 if moved else 6))),
            Button("out", "Out", on_press=-1),
        ).scope("host")

    app = App[bool, int](initial=False, view=view, update=lambda m, _: (not m, none()))
    size = Size(12, 5)
    state = app.start()
    for _ in range(12):
        state = ongoing(app.key(state, Key("\t"), size=size if sized else None))
    for _ in range(3):
        assert state.focus == ("host", "out")
        assert [line.strip() for line in state.lines(size)[:2]] == ["10", "11"]
        assert state.hit_test(size, 0, 1) == ("host", "b", "11")
        state = ongoing(app.send(state, 1))
