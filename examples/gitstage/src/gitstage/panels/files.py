"""One scrollable row source across all file sections."""

from typing import Never

from tubame.core import ControlState, Palette, PressableRows, Span, Style, Text, View

from gitstage.messages import Select
from gitstage.model import Model, entry_key
from gitstage.panels.shared import empty
from gitstage.repository import records
from gitstage.repository.records import Entry


def files_body(m: Model) -> View[Select]:
    """Give ScrollView one direct row source across all three sections."""
    if not m.snapshot.changed_count:
        return empty("Working tree clean")

    def content(entry: Entry, _: ControlState) -> View[Never]:
        section = entry.section
        selected = m.pick == (section, entry.path)
        staged = section == records.STAGED
        key = Style(foreground=Palette.success if staged else Palette.error, bold=True)
        if entry.conflicted:
            code = entry.status
        elif section == records.UNTRACKED:
            code = "??"
        else:
            code = f"{entry.status} " if staged else f" {entry.status}"
        row = Text(
            Span(f" {'›' if selected else ' '} ", Style(bold=True) if selected else Style()),
            Span(code, key),
            Span(f" {entry.path}"),
        )
        if selected:
            row = row.style(Style(reverse=True))
        return row.frame(height=1).expand()

    return PressableRows(
        m.snapshot.flat(),
        key=lambda entry: entry_key(entry.section, entry.path),
        content=content,
        on_press=lambda entry: Select(entry.section, entry.path),
    )
