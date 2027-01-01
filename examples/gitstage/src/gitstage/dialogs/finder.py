"""A local jump dialog. Typing never moves the underlying selection or starts Git."""

from collections.abc import Iterator
from dataclasses import replace

from tubame.builtin.layout import VStack
from tubame.builtin.widgets import Dialog, TextField
from tubame.core import KeyCode, Palette, Style, Text, View

from gitstage.messages import Action, Msg, Select
from gitstage.model import Model, Search, file_ident


def candidates(m: Model) -> Iterator[tuple[str, Select]]:
    """Pair human-readable labels with the same messages as clicks on rows."""
    match m.tab:
        case "files":
            for entry in m.snapshot.flat():
                yield f"{entry.section}  {entry.path}", Select(entry.section, entry.path)
        case "branches":
            for branch in m.snapshot.branches:
                yield f"{branch.name}  {branch.subject}", Select("branch", branch.name)
        case "commits":
            if m.opened is None:
                for commit in m.snapshot.commits:
                    yield f"{commit.sha}  {commit.subject}", Select("commit", commit.sha)
            else:
                for file in m.files or ():
                    yield file.path, Select("file", file_ident(m.opened, file.path))
        case "stash":
            for stash in m.snapshot.stashes:
                yield f"stash@{{{stash.index}}}  {stash.message}", Select("stash", str(stash.index))


def finder(m: Model, search: Search) -> View[Msg]:
    """Keep focus in the editor while the arrow keys move through matches."""
    query = search.query.casefold()
    matches = [(label, pick) for label, pick in candidates(m) if query in label.casefold()]
    field: View[Msg] = TextField("query", search.query, on_change=Search)
    rows: list[View[Msg]] = []
    if matches:
        count = len(matches)
        index = min(search.index, count - 1)
        field = (
            field.bind(KeyCode.DOWN, replace(search, index=(index + 1) % count), priority=True)
            .bind(KeyCode.UP, replace(search, index=(index - 1) % count), priority=True)
            .bind(KeyCode.ENTER, matches[index][1], priority=True)
        )
        start = max(0, min(index - 2, count - 5))
        for i, (label, _) in enumerate(matches[start : start + 5], start):
            rows.append(Text(label).style(Style(reverse=i == index)).frame(height=1).expand())
        hint = f"{index + 1}/{count}   ↑ ↓ move   Enter jump   Esc cancel"
    else:
        hint = "No matches   Esc cancel"
    body = VStack(field, *rows, Text(hint).foreground(Palette.secondary)).frame(min_width=44, max_width=72)
    return Dialog("find", body, title="Find in panel", on_dismiss=Action.CLOSE, padding=1)
