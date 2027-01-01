"""A controlled line picker. Tubame owns scrolling; the model owns selection."""

from dataclasses import dataclass, replace
from typing import Never

from tubame.core import Command, ControlState, Palette, PressableRows, ScrollView, Style, Text, View, request_focus


@dataclass(frozen=True)
class Selection:
    """Cursor and optional anchor are offsets in the list of changed rows."""

    changes: tuple[int, ...]
    cursor: int = 0
    anchor: int | None = None

    @property
    def row(self) -> int:
        return self.changes[self.cursor]

    @property
    def selected(self) -> range:
        other = self.row if self.anchor is None else self.changes[self.anchor]
        return range(min(self.row, other), max(self.row, other) + 1)

    def move(self, delta: int) -> "Selection":
        return replace(self, cursor=max(0, min(self.cursor + delta, len(self.changes) - 1)))

    def extend(self) -> "Selection":
        return replace(self, anchor=self.cursor if self.anchor is None else None)

    def focus(self) -> Command[Never]:
        return request_focus("lines", str(self.row))


def view(lines: tuple[str, ...], visible: range, selection: Selection) -> View[Selection]:
    """Keep context visible and give each row a stable hunk-relative key."""
    selected = selection.selected

    def content(row: int, _: ControlState) -> View[Never]:
        text = lines[visible[row]]
        color = Palette.success if text.startswith("+") else Palette.error if text.startswith("-") else None
        style = Style(foreground=color, reverse=color is not None and row in selected, bold=row == selection.row)
        return Text(("› " if row == selection.row else "  ") + text).style(style).expand()

    def choose(row: int) -> Selection:
        if row not in selection.changes:
            return selection
        return replace(selection, cursor=selection.changes.index(row))

    rows = PressableRows(range(len(visible)), key=str, content=content, on_press=choose)
    return ScrollView(rows, height=80).scope("lines")
