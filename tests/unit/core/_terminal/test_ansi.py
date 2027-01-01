from tubame.core import Cell, Color, ColorDepth, ResolvedStyle
from tubame.core._terminal.ansi import detect, encode, sgr


def test_depth_precedence() -> None:
    assert detect({}) == ColorDepth.ANSI16
    assert detect({"TERM": "xterm-256color"}) == ColorDepth.ANSI256
    assert detect({"COLORTERM": "24bit"}) == ColorDepth.TRUECOLOR
    assert detect({"TERM": "xterm-direct"}) == ColorDepth.TRUECOLOR
    assert detect({"NO_COLOR": "1"}, ColorDepth.TRUECOLOR) == ColorDepth.MONO
    assert detect({"TERM": "dumb"}, ColorDepth.TRUECOLOR) == ColorDepth.MONO
    assert detect({"NO_COLOR": ""}, ColorDepth.TRUECOLOR) == ColorDepth.TRUECOLOR
    assert detect({"COLORTERM": "truecolor"}, ColorDepth.ANSI16) == ColorDepth.ANSI16


def test_color_reduction() -> None:
    style = ResolvedStyle(foreground=Color.hex("#ff0000"), background=Color.indexed(21), bold=True, italic=True)
    assert sgr(style, ColorDepth.TRUECOLOR) == "\x1b[1;3;38;2;255;0;0;48;5;21m"
    assert sgr(style, ColorDepth.ANSI256) == "\x1b[1;3;38;5;196;48;5;21m"
    assert sgr(style, ColorDepth.ANSI16) == "\x1b[1;3;91;104m"
    assert sgr(style, ColorDepth.MONO) == ""
    assert sgr(ResolvedStyle(), ColorDepth.TRUECOLOR) == ""
    assert (
        sgr(ResolvedStyle(background=Color.green, dim=True, underline=True, reverse=True), ColorDepth.ANSI16)
        == "\x1b[2;4;7;42m"
    )


def test_coalesced_runs_do_not_leak_across_rows() -> None:
    style = ResolvedStyle(foreground=Color.green)
    row = (Cell("日", style, 2), Cell("", style, 0), Cell("a", style), Cell(" "), Cell("z", style))
    assert encode(row, ColorDepth.TRUECOLOR) == "\x1b[32m日a\x1b[0m \x1b[32mz\x1b[0m"
    assert encode(row, ColorDepth.MONO) == "日a z"
