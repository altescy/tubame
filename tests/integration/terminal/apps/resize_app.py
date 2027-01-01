"""Deterministic row markers for end-to-end screen comparisons."""

import sys

from tubame.builtin.layout import VStack
from tubame.builtin.widgets import Button, Rule
from tubame.core import App, Color, Done, FullScreen, Inline, Text, Theme, View


def view(_: int) -> View[int]:
    return VStack(Button("exit", "EXIT", on_press=1), Rule(), Text("0123456789" * 6), Rule(), Text("END"))


app = App[int, int](initial=0, view=view, update=lambda _, m: Done(m), theme=Theme(background=Color.blue))

if __name__ == "__main__":
    app.run(FullScreen() if sys.argv[1] == "full" else Inline(keep=sys.argv[1] == "keep"))
