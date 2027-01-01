"""A local conflict editor. Choices remain in memory until the parent confirms."""

from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import Never

from tubame.builtin.layout import VStack
from tubame.builtin.widgets import Button, Dialog
from tubame.core import KeyCode, LazyVStack, Palette, ScrollView, Text, View

from gitstage.repository.conflicts import Choice, Conflict


class Resolve(Enum):
    OPEN = auto()
    PREVIOUS = auto()
    NEXT = auto()
    REVIEW = auto()
    BACK = auto()
    UP = auto()
    DOWN = auto()


type Input = Resolve | Choice


@dataclass(frozen=True)
class Editor:
    choices: tuple[Choice | None, ...]
    current: int = 0
    preview: tuple[str, ...] | None = None

    @property
    def scope(self) -> str:
        return "result" if self.preview is not None else str(self.current)

    def choose(self, choice: Choice) -> "Editor":
        values = list(self.choices)
        values[self.current] = choice
        following = values.index(None) if None in values else self.current
        return Editor(tuple(values), following)

    def move(self, delta: int) -> "Editor":
        return replace(self, current=(self.current + delta) % len(self.choices))

    def review(self, conflict: Conflict, lines: tuple[str, ...]) -> "Editor":
        if None in self.choices:
            return replace(self, current=self.choices.index(None))
        choices = tuple(choice for choice in self.choices if choice is not None)
        return replace(self, preview=conflict.splice(lines, choices))


def dialog(editor: Editor, conflict: Conflict, lines: tuple[str, ...], name: str) -> View[Input]:
    """One scoped scroll position per block, plus a final full-file preview."""
    block = conflict.blocks[editor.current]
    choice = editor.choices[editor.current]
    if editor.preview is None:
        title = f"Conflict {editor.current + 1}/{len(editor.choices)} · {choice or 'undecided'} · {name}"
        start = max(0, block.start - 2)
        visible = lines[start : block.end + 3]
        hint = "o ours   t theirs   b both   [ ] move"
        button = "Review result" if None not in editor.choices else "Next unresolved"
    else:
        title = f"Review result · {name}"
        start = 0
        visible = editor.preview or ("(empty file)",)
        hint = "Esc edit choices   j/k scroll"
        button = "Save and stage…"

    def line(i: int) -> View[Never]:
        row = Text(visible[i]).expand()
        index = i + start
        if editor.preview is not None:
            return row
        if index in conflict.markers:
            return row.foreground(Palette.warning).bold()
        if choice and any(index in keep for keep in block.keep(choice)):
            return row.foreground(Palette.success).bold()
        return row

    body: View[Input] = VStack(
        Text(hint).foreground(Palette.secondary),
        ScrollView(LazyVStack(len(visible), content=line), height=9).scope(editor.scope),
        Button("accept", button, on_press=Resolve.REVIEW),
    ).frame(min_width=40, max_width=86)
    if editor.preview is None:
        for key, side in (("o", Choice.OURS), ("t", Choice.THEIRS), ("b", Choice.BOTH)):
            body = body.bind(key, side, priority=True)
        body = body.bind("[", Resolve.PREVIOUS).bind("]", Resolve.NEXT)
    body = body.bind("j", Resolve.DOWN).bind("k", Resolve.UP)
    body = body.bind(KeyCode.DOWN, Resolve.DOWN, priority=True).bind(KeyCode.UP, Resolve.UP, priority=True)
    return Dialog("resolve", body, title=title, on_dismiss=Resolve.BACK, padding=1)
