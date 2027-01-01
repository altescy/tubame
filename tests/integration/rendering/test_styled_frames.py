from typing import assert_type

from tubame.builtin.layout import VStack
from tubame.builtin.widgets import Button
from tubame.core import App, Cell, Color, Done, Frame, FullScreen, Palette, Size, Span, Style, Text, Theme, View
from tubame.core._terminal.ansi import encode
from tubame.core._terminal.screen import Screen
from tubame.core.style import ColorDepth


def test_style_modifiers_keep_types_and_geometry() -> None:
    button = Button("go", "OK", on_press=3)
    styled = button.bold().foreground(Color.cyan).dim().italic().underline().reverse()
    assert_type(styled, View[int])
    app = App[int, int](initial=0, view=lambda _: styled, update=lambda s, m: Done(m))
    state = app.start()
    assert state.lines(Size(8, 1)) == ("› OK  ",)
    assert app.key(state, " ") == Done(3)
    assert state.cells(Size(8, 1))[0][0].style.bold


def test_padding_order_and_inheritance() -> None:
    a = Text("x").background(Color.green).padding()
    b = Text("y").padding().background(Color.green)
    theme = Theme(primary=Color.red)
    view = VStack(a, b, Text("z").bold(False)).bold().foreground(Palette.primary)
    app = App[int, int](initial=0, view=lambda _: view, update=lambda m, _: Done(m), theme=theme)
    frame = app.start().cells(Size(8, 10))
    assert frame[0][0].style.background == Color.default
    assert frame[1][1].style.background == Color.green
    assert frame[3][0].style.background == Color.green
    assert frame[1][1].style.foreground == Color.red
    assert frame[1][1].style.bold and not frame[6][0].style.bold


def test_spans_wrap_keep_width_and_sanitize_controls() -> None:
    title = Text(Span("ひ", Style(foreground=Palette.success)), Span("\u3099", Style(bold=True)), "日", Span("\x1bX"))
    app = App[int, int](
        initial=0, view=lambda _: title, update=lambda m, _: Done(m), theme=Theme(success=Color.magenta)
    )
    state = app.start()
    size = Size(2, 3)
    frame = state.cells(size)
    assert_type(frame, Frame)
    assert state.lines(size) == ("び", "日", "?X")
    assert frame[0][0].style.foreground == Color.magenta
    assert not frame[0][0].style.bold
    assert frame[0][1] == Cell("", frame[0][0].style, 0)
    assert encode(frame[2], ColorDepth.TRUECOLOR) == "?X"


def test_style_only_changes_redraw_one_row() -> None:
    def view(m: int) -> View[int]:
        return VStack(Text("fixed"), Button("b", "state", on_press=1).foreground(Color.red if m else Color.blue))

    app = App[int, int](initial=0, view=view, update=lambda _, m: Done(m))
    size = Size(30, 3)
    a, b = app.start(), app.snapshot(1, focus=("b",))
    assert a.lines(size) == b.lines(size)
    assert a.cells(size) != b.cells(size)
    writes: list[str] = []
    screen = Screen(writes.append, 3, full=False, keep=True, depth=ColorDepth.ANSI16)
    for state in (a, b, b):
        screen.draw(state.cells(size))
    assert len(writes) == 2
    assert "fixed" not in writes[1]
    assert "\x1b[1;7;31m› state  \x1b[0m" in writes[1]


def test_full_canvas_preserves_content_and_fills_root_background() -> None:
    theme = Theme(background=Color.blue)
    for bg in (None, Color.red, Color.default):
        root = Text("日").style(Style(background=bg))
        state = App[int, int](
            initial=0, view=lambda _, root=root: root, update=lambda m, _: Done(m), theme=theme
        ).start()
        size = state.size(FullScreen(), 5, 3)
        assert state.lines(size) == ("日",)
        frame = state.cells(size, fill=True)
        assert len(frame) == 3 and all(len(row) == 5 for row in frame)
        assert frame[0][1].width == 0
        assert frame[-1][-1].style.background == (bg if bg is not None else Color.blue)
        assert frame[-1][-1].text == " "
