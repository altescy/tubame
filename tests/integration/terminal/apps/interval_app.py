"""Exercise two distant edits and a wide glyph at a terminal boundary."""

import sys

from tubame.core import App, Color, Done, FullScreen, Inline, Key, Span, Style, Text, View, none


def view(step: int) -> View[int]:
    left = ("日a", "a日", "xyz")[step]
    right = ("日", "界", "xy")[step]
    style = Style(foreground=Color.red, underline=True) if step == 1 else Style()
    # The emulator is 46 columns wide. Inline reserves its rightmost column.
    gap = 40 if sys.argv[1] == "full" else 39
    line = Text(">", Span(left, style), "." * gap, Span(right, style))
    return line.bind(Key("n"), (step + 1) % 3).bind(Key("q"), -1)


if __name__ == "__main__":
    app = App[int, int](initial=0, view=view, update=lambda n, m: Done(n) if m < 0 else (m, none()))
    app.run(FullScreen() if sys.argv[1] == "full" else Inline(keep=False))
