"""Compare semantic colors, non-color cues and geometry across themes."""

from dataclasses import replace

import pytest

from tubame.builtin.content import Markdown, Spinner
from tubame.builtin.layout import VStack
from tubame.builtin.widgets import (
    Button,
    ButtonVariant,
    Checkbox,
    Choice,
    Dialog,
    ListView,
    Panel,
    ProgressBar,
    RadioGroup,
    Rule,
    Select,
    Switch,
    Tabs,
    TextField,
)
from tubame.core import (
    App,
    Border,
    Color,
    Done,
    FocusGroup,
    FullScreen,
    Inline,
    Palette,
    Pressable,
    PressableRows,
    Size,
    Style,
    Symbols,
    Text,
    Theme,
    Themed,
    View,
    none,
)
from tubame.core._app import Renderer
from tubame.core._terminal.ansi import encode
from tubame.core.style import ColorDepth


@pytest.mark.parametrize("mode", [FullScreen(), Inline(keep=False)])
@pytest.mark.parametrize("width", [40, 80, 120, 160])
def test_theme_change_preserves_geometry(mode: FullScreen | Inline, width: int) -> None:
    themes = (Theme(), Theme.dark(), Theme.light())

    def view(_: int) -> View[int]:
        return VStack(
            *(Button(v.name, "日本語 👋", variant=v, on_press=i) for i, v in enumerate(ButtonVariant)),
            Checkbox("alerts", "Notify", True, on_change=int),
            Button("skip", "Skip", on_press=2).disabled(),
        )

    app = App[int, int](initial=0, view=view, update=lambda _, msg: (msg, none()), theme=lambda i: themes[i])
    state = app.start()
    renderer = Renderer()
    size = Size(width, 6)
    lines = state.lines(size)
    for i, theme in enumerate(themes):
        step = app.send(state, i)
        assert not isinstance(step, Done)
        state = step[0]
        measured, frame = renderer.render(state, mode, width, 6)
        assert frame == state.cells(measured, fill=isinstance(mode, FullScreen))
        assert state.lines(size) == lines and state.focus == ("primary",)
        assert state.hit_test(size, 4, 0) == state.focus
        assert frame[0][0].style.foreground == theme.primary
        assert frame[0][0].style.underline and frame[0][0].style.reverse
        assert frame[1][2].style.bold and frame[1][2].style.foreground == (theme.secondary if i else Color.bright_white)
        assert frame[1][2].style.background == theme.surface
        assert frame[3][0].style.foreground == theme.error
        assert frame[4][2].style.foreground == theme.success
        assert frame[5][0].style.dim and ("skip",) not in state.focus_paths()
        for depth in ColorDepth:
            assert "› " in encode(frame[0], depth)
            assert "✓" in encode(frame[4], depth)


def test_custom_style_and_marks() -> None:
    def view(_: int) -> View[int]:
        return VStack(
            Button("ok", "OK", on_press=1).style(focused=Style(foreground=Color.green, reverse=False)),
            Checkbox("x", "Check", True, on_change=int, symbols=Symbols.ascii()),
        )

    state = App[int, int](initial=0, view=view, update=lambda _, i: Done(i)).start()
    size = Size(20, 2)
    ink = state.cells(size)[0][0].style
    assert ink.foreground == Color.green and not ink.reverse
    assert "[x]" in state.lines(size)[1]
    with pytest.raises(ValueError):
        Symbols(checked="\n")


def test_focus_and_selection_are_distinct_without_sgr() -> None:

    options = (Choice("a", "Sea", 1), Choice("b", "Air", 2))

    def view(_: int) -> View[int]:
        return VStack(
            Tabs("tabs", options, 1, on_change=int),
            RadioGroup("radio", options, 1, on_change=int),
            Switch("wifi", "Wi-Fi", False, on_change=int),
            Select("mode", options, 1, on_change=int),
            Button("no", "Off", on_press=0).disabled(),
        )

    state = (
        App[int, int](initial=0, view=view, update=lambda _, n: Done(n), color_depth=ColorDepth.MONO)
        .start()
        .focused("radio", "b")
    )
    rows = state.cells(Size(32, 6))
    plain = [encode(row, ColorDepth.MONO).rstrip() for row in rows]
    assert all("\x1b" not in line for line in plain)
    assert "Sea ✓" in plain[0] and "◉ Sea" in plain[1] and "› ○ Air" in plain[2]
    assert "○ OFF" in plain[3] and "‹ Sea ›" in plain[4] and plain[5] == "-[Off]"


def test_content_hierarchy_and_local_overrides() -> None:

    body = VStack(
        Markdown("# Title\n## Details\n- [x] Done\n> Note"),
        Spinner(0, color=Palette.warning),
        ProgressBar(0.125).frame(width=4),
        Checkbox("wifi", "Wi-Fi", True, on_change=int).foreground(Color.red),
    )
    theme = Theme.light()
    app = App[int, int](initial=0, view=lambda _: body, update=lambda _, n: Done(n), theme=theme)
    state = app.start()
    frame = state.cells(Size(20, 8))
    assert frame[0][0].style.underline and frame[0][0].style.foreground == theme.primary
    assert frame[1][0].style.foreground == theme.secondary and not frame[1][0].style.underline
    assert frame[2][0].style.foreground == theme.success and frame[3][0].style.foreground == theme.secondary
    assert frame[4][0].style.foreground == theme.warning and frame[5][0].text == "▌"
    assert frame[6][0].style.foreground == Color.red
    dialog = Dialog(
        "help", Text("OK"), title="", on_dismiss=0, border=Border.double, padding=1, style=Style(foreground=Color.green)
    )
    panel = App[int, int](initial=0, view=lambda _: dialog, update=lambda _, n: Done(n)).start().cells(Size(20, 8))
    assert panel[0][0].text == "╔" and panel[0][0].style.foreground == Color.green and panel[2][2].text == "O"


@pytest.mark.parametrize("gap", [0, 1, 3])
def test_themed_projection_and_caret(gap: int) -> None:
    theme = Theme(symbols=Symbols.ascii(), control_gap=gap)

    def view(_: int) -> View[int]:
        return VStack(
            TextField("edit", "hi", on_change=len),
            Pressable("custom", Themed(lambda t: Text(t.symbols.checked)), on_press=1),
            Rule(),
            ProgressBar(0.5),
            Checkbox("global", "Flag", True, on_change=int),
            Checkbox("local", "Flag", True, on_change=int, symbols=Symbols(checked="Y")),
        )

    state = App[int, int](initial=0, view=view, update=lambda _, n: Done(n), theme=theme).start()
    size = Size(16, 6)
    lines = [s.rstrip() for s in state.lines(size)]
    assert lines[:4] == [">" + " " * gap + "hi_", "[x]", "-" * 16, "=" * 8 + "." * 8]
    assert lines[4].lstrip() == "[x] Flag" and lines[5].lstrip() == "Y Flag"
    assert state.hit_test(size, 1 + gap, 0) == ("edit",)
    assert state.hit_test(size, 2, 1) == ("custom",)
    with pytest.raises(ValueError):
        Theme(control_gap=-1)
    with pytest.raises(ValueError):
        Symbols(focus="日")


def test_themed_builder_cannot_hide_controls() -> None:
    view = Themed(lambda _: FocusGroup("modal", Text("Loading"), modal=True))
    state = App[int, int](initial=0, view=lambda _: view, update=lambda _, n: Done(n)).start()
    with pytest.raises(ValueError, match="Themed requires passive content"):
        state.lines(Size(10, 2))


def test_toggle_density_in_live_collection() -> None:
    app = App[int, int](
        initial=1,
        view=lambda _: ListView(
            "rows", range(10000), key=str, content=lambda i: Text(f"Row {i}"), on_select=int, height=3
        ),
        update=lambda _, n: (n, none()),
        theme=lambda n: Theme(control_gap=n),
    )
    state = app.start().focused("rows", "9999")
    renderer = Renderer()
    for gap in (1, 0, 3, 0):
        step = app.send(state, gap)
        assert not isinstance(step, Done)
        state = step[0]
        size, frame = renderer.render(state, FullScreen(), 16, 3)
        assert frame == state.cells(size, fill=True)
        assert state.lines(size)[2].startswith("›" + " " * gap + "Row 9999")
        assert state.hit_test(size, 1 + gap, 2) == state.focus


def test_panel_titles_and_tab_focus() -> None:
    body = VStack(
        Panel(Text("Example"), title="Info"),
        Tabs("tab", [Choice("a", "One", 1), Choice("b", "Two", 2)], 2, on_change=int),
    )
    theme = Theme.dark()
    state = App[int, int](initial=0, view=lambda _: body, update=lambda _, n: Done(n), theme=theme).start()
    size = Size(32, 4)
    frame = state.cells(size)
    assert frame[0][0].style.foreground == theme.muted
    assert frame[0][3].style.bold and not frame[0][0].style.bold
    tabs = state.lines(size)[3]
    focused = frame[3][tabs.index("One")].style
    selected = frame[3][tabs.index("Two")].style
    assert focused.underline and not focused.reverse
    assert selected.reverse and not selected.underline


@pytest.mark.parametrize("variant", list(ButtonVariant))
def test_flat_and_monochrome_buttons_share_targets(variant: ButtonVariant) -> None:
    app = App[int, int](
        initial=0, view=lambda _: Button("go", "日本", variant=variant, on_press=1), update=lambda _, i: (i, none())
    )
    mono = replace(app, color_depth=ColorDepth.MONO)
    color = app.start()
    step = mono.key(mono.start(), "\r")
    assert not isinstance(step, Done)
    plain = step[0]
    size = Size(8, 1)
    assert color.lines(size) == ("› 日本  ",)
    assert plain.lines(size) == (("› 日本  " if variant is ButtonVariant.ghost else "›[日本] "),)
    for x in range(8):
        assert color.hit_test(size, x, 0) == plain.hit_test(size, x, 0) == ("go",)
    for width in range(2, 9):
        assert color.size(Inline(), width, 12) == plain.size(Inline(), width, 12)


def test_focused_border_only_changes_decoration() -> None:
    field = TextField("name", "Hi", on_change=str)
    edge = Style(foreground=Color.red, bold=False)
    accent = Style(foreground=Color.green, bold=True)
    panel = Panel(field, title="Name", style=edge, focused=accent)
    custom = field.border(None, title="Name", style=edge, focused=accent)
    size = Size(20, 5)
    for content in (panel, custom):
        app = App[str, str](
            initial="",
            view=lambda _, content=content: VStack(content.scope("form"), Button("next", "Next", on_press="")),
            update=lambda m, _: Done(m),
        )
        inside = app.start()
        outside = inside.focused("next")
        before, after = inside.cells(size), outside.cells(size)
        assert before[0][0].style.foreground == Color.green
        assert before[0][3].style.bold and not after[0][3].style.bold
        assert after[0][0].style.foreground == Color.red
        assert before[1][3].style.foreground != Color.green
        assert inside.hit_test(size, 3, 1) == outside.hit_test(size, 3, 1) == ("form", "name")
        assert inside.size(Inline(), 20, 5) == outside.size(Inline(), 20, 5)


def test_row_appearance_tracks_monochrome_even_when_reusing_the_same_view() -> None:
    rows = PressableRows(
        ("go",),
        key=str,
        content=lambda name, state: Text(
            state.theme.marker(state.focused) + (f"[{name}]" if state.monochrome else f" {name} ")
        ),
        on_press=str,
    )
    app = App[str, str](initial="", view=lambda _: rows, update=lambda m, _: Done(m))
    renderer = Renderer()
    for depth in (ColorDepth.TRUECOLOR, ColorDepth.MONO, ColorDepth.TRUECOLOR):
        state = replace(app, color_depth=depth).start()
        assert renderer.render(state, FullScreen(), 12, 2)[1] == state.cells(Size(12, 2), fill=True)
