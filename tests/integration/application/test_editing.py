"""Editing flows across routing, rendering, controlled updates and terminal coordinates."""

from dataclasses import replace
from typing import Never

import pytest

from tubame.builtin.layout import VStack
from tubame.builtin.widgets import Button, TextArea, TextField
from tubame.core import (
    App,
    Color,
    ColorDepth,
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
    Style,
    Text,
    Theme,
    View,
    none,
)


def ongoing[S, M](step: Step[S, M]) -> State[S, M]:
    assert not isinstance(step, Done)
    return step[0]


def editor(text: str) -> App[str, str]:
    return App(
        initial=text,
        view=lambda s: TextArea("body", s, on_change=str, height=4).scope("document").map(str),
        update=lambda _, v: (v, none()),
        theme=Theme(selection=Color.green),
    )


@pytest.mark.parametrize("cluster", ["e\u0301", "👨‍👩‍👧‍👦", "🇯🇵", "👍🏽", "1️⃣", "क्‍ष", "한"])
def test_cluster_navigation_and_deletion(cluster: str) -> None:
    app = editor("a" + cluster + "b")
    before = ongoing(app.key(app.start(), Key(KeyCode.LEFT)))
    left = ongoing(app.key(before, Key(KeyCode.LEFT)))
    assert left.cursor == 1
    assert ongoing(app.key(left, Key(KeyCode.RIGHT))).cursor == 1 + len(cluster)
    assert ongoing(app.key(before, "\x7f")).model == "ab"
    assert ongoing(app.key(left, Key(KeyCode.DELETE))).model == "ab"
    selected = ongoing(app.key(before, Key(KeyCode.LEFT, shift=True)))
    assert selected.selection == (1, len(cluster) + 1)
    assert ongoing(app.paste(selected, "日")).model == "a日b"


def test_drag_selection_and_shift_click_are_local() -> None:
    app = editor("a👩‍💻bc")
    size = Size(20, 4)
    initial = app.start()
    assert ongoing(app.mouse(initial, Mouse(3, 0, drag=True), size=size)) == initial
    start = ongoing(app.mouse(initial, Mouse(4, 0), size=size))
    assert start.cursor == 1
    for event in (Mouse(6, 0, drag=True), Mouse(6, 0, shift=True)):
        end = ongoing(app.mouse(start, event, size=size))
        assert end.selection == (1, 5)
        frame = end.cells(size)
        assert frame[0][3].text == "👩‍💻" and frame[0][4].width == 0
        assert all(c.style.background == Color.green for c in frame[0][3:6])
        assert not frame[0][6].style.underline
        assert ongoing(app.key(end, "X")).model == "aXc"
    with pytest.raises(ValueError):
        Mouse(0, 0, MouseButton.RIGHT, drag=True)


def test_paste_is_one_literal_update_and_cannot_run_shortcuts() -> None:
    calls: list[str] = []

    def changed(value: str) -> str:
        calls.append(value)
        return value

    app = App[str, str](
        initial="old",
        view=lambda s: VStack(TextField("t", s, on_change=changed), Button("q", "Quit", on_press="quit")).bind(
            Key("x"), "quit", priority=True
        ),
        update=lambda _, s: (s, none()),
    )
    full = ongoing(app.key(app.start(), "\x01"))
    assert full.selection == (0, 3)
    pasted = ongoing(app.paste(full, "x\r\nY\t\x1b\x00"))
    assert calls == ["x Y    "] and pasted.model == calls[0] and pasted.selection is None
    button = ongoing(app.key(pasted, "\t"))
    assert ongoing(app.paste(button, "\rx")) == button
    assert ongoing(app.key(full, "\t")).selection is None


def test_shift_vertical_and_multiline_replace() -> None:
    app = editor("abcdefghi")
    size = Size(6, 4)
    up = ongoing(app.key(app.start(), Key(KeyCode.UP, shift=True), size=size))
    assert up.selection == (3, 9)
    assert ongoing(app.paste(up, "!㊗️\r\nline")).model == "abc!㊗️\nline"
    assert ongoing(app.key(up, Key(KeyCode.RIGHT))).cursor == 9
    assert ongoing(app.key(up, Key(KeyCode.LEFT))).cursor == 3


def test_focus_style_and_lazy_diagnostics() -> None:
    built: list[int] = []

    def label(i: int, control: ControlState) -> View[Never]:
        built.append(i)
        return Text(str(i)).expand()

    rows = PressableRows(range(10000), key=str, content=label, on_press=int).style(focused=Style(bold=True))
    body = VStack(
        ScrollView(rows, height=3).scope("rows"),
        Button("off", "Off", on_press=1).disabled(style=Style(italic=True)),
        Button("go", "Go", on_press=2),
    )
    app = App[int, int](initial=0, view=lambda _: body, update=lambda _, i: Done(i))
    state = app.start().focused("rows", "9999")
    assert next(state.focus_paths()) == ("rows", "0") and not built
    assert len(list(state.focus_paths())) == 10001 and not built
    assert state.cells(Size(14, 5))[0][0].style.bold
    assert built == [9997, 9998, 9999]
    frame = state.focused("go").cells(Size(14, 5))
    assert not frame[0][0].style.bold and frame[3][0].style.italic
    with pytest.raises(ValueError, match="save"):
        VStack(Button("save", "Save", on_press=1), Button("save", "Save", on_press=2))


def test_word_selection_and_shift_end_preserve_original_offsets() -> None:
    app = editor("日👩‍💻 e\u0301")
    selected = ongoing(app.key(app.start(), Key(KeyCode.LEFT, ctrl=True, shift=True)))
    assert selected.selection == (5, 7)
    first = ongoing(app.key(selected, Key(KeyCode.LEFT, ctrl=True)))
    assert first.cursor == 0 and first.selection is None
    end = ongoing(app.key(first, Key(KeyCode.END, shift=True)))
    assert end.selection == (0, 7)
    assert ongoing(app.key(end, "X")).model == "X"
    assert ongoing(app.key(first, Key(KeyCode.RIGHT, ctrl=True))).cursor == 5


def test_controlled_update_clamps_selection_to_surviving_clusters() -> None:
    app = editor("abcde")
    selected = ongoing(app.key(app.start(), Key("a", ctrl=True)))
    shorter = ongoing(app.send(selected, "e\u0301"))
    assert shorter.selection == (0, 2)
    assert ongoing(app.key(shorter, Key(KeyCode.BACKSPACE))).model == ""


def test_pointer_and_scroll_share_one_bounded_row_projection() -> None:
    built: list[int] = []

    def display(i: int, control: ControlState) -> View[Never]:
        built.append(i)
        return Text(str(i)).expand()

    rows = PressableRows(range(10000), key=str, content=display, on_press=int)
    app = App[int, int](initial=0, view=lambda _: ScrollView(rows, height=3), update=lambda _, i: (i, none()))
    current = app.start().focused("9000")
    clicked = ongoing(app.mouse(current, Mouse(0, 0), size=Size(12, 3)))
    assert clicked.model == 8998 and clicked.focus == ("8998",)
    assert built == [8998, 8999, 9000]


def test_paste_and_selection_respect_modal_capture() -> None:
    def view(opened: bool) -> View[bool]:
        field = TextField("body", "unchanged", on_change=lambda _: False)
        if not opened:
            return field
        return VStack(field, FocusGroup("modal", Button("close", "Close", on_press=False), modal=True))

    app = App[bool, bool](initial=False, view=view, update=lambda _, v: (v, none()))
    selected = ongoing(app.key(app.start(), Key("a", ctrl=True)))
    modal = ongoing(app.send(selected, True))
    assert list(modal.focus_paths()) == [("modal", "close")]
    assert modal.selection is None and ongoing(app.paste(modal, "\r")) == modal
    assert ongoing(app.key(modal, "\r")).selection is None


def test_modal_collision_survives_grouping_mapping_and_scoping() -> None:
    hidden = Button("x", "Hidden", on_press="bad").scope("top")
    lower = FocusGroup("lower", Text("lower"), modal=True)
    top = FocusGroup("top", Button("x", "OK", on_press="ok"), modal=True)
    background = VStack(hidden, lower).scope("root").map(str).bind(Key("q"), "quit")
    with pytest.raises(ValueError, match="duplicate control path.*root.*top.*x"):
        VStack(background, top.scope("root"))


def test_drag_survives_only_stable_editor_and_fresh_press() -> None:
    app = editor("abcdef")
    size = Size(20, 4)
    down = ongoing(app.mouse(app.start(), Mouse(3, 0), size=size))
    drag = Mouse(5, 0, drag=True)
    released = ongoing(app.mouse(down, Mouse(3, 0, release=True), size=size))
    assert ongoing(app.mouse(released, drag, size=size)).selection is None
    blank = ongoing(app.mouse(down, Mouse(18, 2), size=size))
    assert ongoing(app.mouse(blank, drag, size=size)).selection is None
    same = ongoing(app.send(down, down.model))
    assert ongoing(app.mouse(same, drag, size=size)).selection == (1, 3)
    other = ongoing(app.send(down, "ABCDEF"))
    assert ongoing(app.mouse(other, drag, size=size)).selection is None


def test_editor_label_is_a_grapheme_boundary() -> None:
    app = App[str, str](
        initial="🇯🇵x", view=lambda s: TextField("body", s, label="🇦", on_change=str), update=lambda _, v: (v, none())
    )
    size = Size(18, 1)
    for x in (3, 4):
        selected = ongoing(app.mouse(app.start(), Mouse(x, 0, shift=True), size=size))
        assert selected.selection == (0, 3)
        assert ongoing(app.paste(selected, "X")).model == "X"


def test_newline_selection_is_visible_without_reflow() -> None:
    app = editor("a\nb")
    home = ongoing(app.key(app.start(), Key(KeyCode.HOME)))
    plain = ongoing(app.key(home, Key(KeyCode.LEFT)))
    selected = ongoing(app.key(home, Key(KeyCode.LEFT, shift=True)))
    size = Size(7, 4)
    assert selected.selection == (1, 2)
    assert selected.cells(size) != plain.cells(size)
    assert tuple(line.replace("=", "_") for line in selected.lines(size)) == plain.lines(size)
    assert selected.lines(size) != plain.lines(size)
    assert ongoing(app.paste(selected, "X")).model == "aXb"


def test_priority_mouse_binding_does_not_begin_drag() -> None:
    app = App[str, str](
        initial="abcdef",
        view=lambda s: TextField("x", s, on_change=str).bind(MouseButton.LEFT, s, priority=True),
        update=lambda _, s: (s, none()),
    )
    size = Size(15, 1)
    down = ongoing(app.mouse(app.start(), Mouse(3, 0), size=size))
    assert ongoing(app.mouse(down, Mouse(5, 0, drag=True), size=size)).selection is None


@pytest.mark.parametrize("width", [1, 3, 8])
def test_forward_newline_selection_marks_empty_line(width: int) -> None:
    app = editor("\na")
    first = ongoing(app.key(app.start(), Key(KeyCode.LEFT)))
    start = ongoing(app.key(first, Key(KeyCode.LEFT)))
    selected = ongoing(app.key(start, Key(KeyCode.RIGHT, shift=True)))
    size = Size(width, 4)
    assert selected.selection == (0, 1)
    caret = next(c for row in selected.cells(size) for c in row if c.text == "a")
    assert caret.style.reverse and caret.style.background == Color.green
    assert ongoing(app.paste(selected, "X")).model == "Xa"


@pytest.mark.parametrize("cluster", ["o", "日", "👩‍💻", "e\u0301", " "])
def test_block_caret_keeps_text_and_pointer_columns_stable(cluster: str) -> None:
    app = editor("c" + cluster + "des")
    size = Size(12, 4)
    at = ongoing(app.mouse(app.start(), Mouse(3, 0), size=size))
    after = ongoing(app.key(at, Key(KeyCode.RIGHT)))
    assert at.lines(size) == after.lines(size)
    cell = at.cells(size)[0][3]
    assert cell.style.reverse and not after.cells(size)[0][3].style.reverse
    for column in range(3, 3 + cell.width):
        assert ongoing(app.mouse(at, Mouse(column, 0), size=size)).cursor == 1
    assert ongoing(app.mouse(at, Mouse(3 + cell.width, 0), size=size)).cursor == 1 + len(cluster)
    assert ongoing(app.key(at, "X")).model == "cX" + cluster + "des"


def test_soft_wrap_caret_follows_wide_glyph_and_monochrome_keeps_marker() -> None:
    app = editor("ab日x")
    size = Size(5, 4)
    state = ongoing(app.mouse(app.start(), Mouse(1, 1), size=size))
    assert state.cursor == 2
    assert state.cells(size)[1][0].style.reverse
    assert ongoing(app.key(state, Key(KeyCode.UP), size=size)).cursor == 0
    mono = replace(app, color_depth=ColorDepth.MONO)
    marked = ongoing(mono.key(mono.start(), Key(KeyCode.HOME)))
    assert "_ab日x" in marked.lines(Size(12, 4))[0]


def test_core_editor_prefix_and_standard_field_share_pointer_offsets() -> None:
    from tubame.core import EditableText

    def view(value: str) -> View[str]:
        return VStack(
            EditableText("bare", value, on_change=str),
            EditableText("custom", value, on_change=str, label=lambda state: "名: " if state.focused else "    "),
            TextField("standard", value, on_change=str),
        )

    app = App[str, str](initial="abc", view=view, update=lambda _, s: (s, none()))
    size = Size(20, 3)
    for index, (name, prefix, offset) in enumerate((("bare", "", 0), ("custom", "名: ", 4), ("standard", "› ", 2))):
        state = app.start().focused(name)
        assert state.lines(size)[index].startswith(prefix + "abc_")
        assert bool(state.cells(size)[index][offset].style.underline) == (name == "standard")
        clicked = ongoing(app.mouse(state, Mouse(offset + 1, index), size=size))
        assert clicked.cursor == 1
        assert ongoing(app.key(clicked, "X")).model == "aXbc"

    with pytest.raises(ValueError, match="single-line"):
        app.snapshot("bad\nvalue")
    bad = EditableText("invalid", "", label=lambda _: "two\nlines", on_change=str)
    with pytest.raises(ValueError, match="single-line"):
        App[str, str](initial="", view=lambda _: bad, update=lambda _, v: Done(v)).start().lines(size)


def test_paste_replaces_selected_draft_and_refreshes_markdown_preview() -> None:
    from tubame.builtin.content import Markdown

    app = App[str, str](
        initial="Old text",
        view=lambda s: VStack(TextArea("draft", s, on_change=str, height=4), Markdown(s)),
        update=lambda _, v: (v, none()),
    )
    selected = ongoing(app.key(app.start(), Key("a", ctrl=True)))
    draft = "# Ready\n- [x] Done\n```py\npass\n```"
    state = ongoing(app.paste(selected, draft))
    assert state.model == draft
    assert [line.rstrip() for line in state.lines(Size(60, 12))][-3:] == ["Ready", "[x] Done", "pass"]
