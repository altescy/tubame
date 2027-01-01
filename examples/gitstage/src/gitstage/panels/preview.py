"""Render the selected diff, conflict, hunk or line range."""

from typing import Never

from tubame.builtin.layout import Split, VStack
from tubame.core import Group, LazyVStack, Palette, ScrollView, Text, View

from gitstage import lines
from gitstage.messages import Msg
from gitstage.model import FILES, SIDE, STASH, Model, scope
from gitstage.panels.shared import empty, outline
from gitstage.repository import records


def preview_title(diff: records.Diff) -> str:
    match diff.kind:
        case "unstaged" | "staged" | "untracked":
            return f"{diff.kind.capitalize()} changes · {diff.name}"
        case "file":
            return f"Patch · {diff.name.partition(':')[2]}"
        case "stash":
            return f"Stash · stash@{{{diff.name}}}"
        case "branch":
            return f"Branch · {diff.name}"
        case "commit":
            return f"Commit · {diff.name}"


def change(diff: records.Diff, active: bool, hunk: int | None = None) -> View[Msg]:
    """Render only the visible lines; leave the path pinned to the panel edge."""
    visible = range(len(diff.lines))
    title = preview_title(diff)
    if diff.added or diff.removed:
        title += f"  +{diff.added} -{diff.removed}"
    if hunk is not None and diff.patch is not None:
        visible = diff.patch.rows[hunk]
        verb = "unstage" if diff.kind == records.STAGED else "stage"
        title = f"Hunk {hunk + 1}/{len(diff.patch.hunks)} · Space {verb} · {diff.name}"

    def line(i: int) -> View[Never]:
        text = diff.lines[visible[i]]
        if text.startswith("+"):
            return Text(text).foreground(Palette.success).expand()
        if text.startswith("-"):
            return Text(text).foreground(Palette.error).expand()
        if text.startswith(("@@", "commit ", "diff --git ")):
            return Text(text).foreground(Palette.secondary).bold().expand()
        return Text(text).expand()

    body = ScrollView(LazyVStack(len(visible), content=line), height=80).scope(scope(diff.kind, diff.name, hunk))
    return outline(body if visible else empty("No textual changes"), title, active)


def empty_preview(m: Model) -> View[Never]:
    """Explain how to get started even when there is no selected row."""
    if m.tab == STASH:
        return empty("No stashes. Press n to stash your changes.")
    if m.tab != FILES:
        return empty("Nothing selected")
    s = m.snapshot
    rows: list[View[Never]] = [
        Text(" Working tree clean").foreground(Palette.success).bold(),
        Text(f" On {s.branch}" + (f" → {s.upstream}" if s.upstream else "")),
    ]
    if s.commits:
        tip = s.commits[0]
        rows.extend(
            (
                Text(f" HEAD  {tip.sha}  {tip.subject}").foreground(Palette.secondary),
                Text(" 2  Switch branches    3  Browse history"),
            )
        )
    else:
        rows.append(Text(" Add a file, then press r to reload."))
    return VStack(*rows, gap=1).expand(vertical=True)


def preview(m: Model) -> View[Msg]:
    active = m.panel != SIDE
    if m.pick is None:
        return outline(empty_preview(m), "Overview", active)
    if m.diff is None:
        return outline(empty("Loading…"), "Diff", active)
    if m.diff.conflict is not None:
        content = m.diff.lines
        conflict = m.diff.conflict
        label = "Conflict" if conflict.has_markers else "Review resolution"

        def line(i: int) -> View[Never]:
            text = content[i]
            if i in conflict.markers:
                return Text(text).bold().foreground(Palette.warning).expand()
            return Text(text).expand()

        rows = LazyVStack(len(m.diff.lines), content=line)
        return outline(ScrollView(rows, height=80).scope(scope(*m.pick)), f"{label} · {m.diff.name}", active)
    if m.selection is not None and m.diff.patch is not None and m.hunk is not None:
        visible = m.diff.patch.rows[m.hunk]
        selection = m.selection
        mode = "Range" if selection.anchor is not None else "Line"
        title = f"{mode} {selection.cursor + 1}/{len(selection.changes)} · {m.diff.name}"
        return outline(lines.view(m.diff.lines, visible, selection), title, True)
    primary = change(m.diff, active, m.hunk)
    if m.diff.companion is None or m.hunk is not None or m.zoom:
        return primary
    return Group(Split("y", collapse_below=12), primary, change(m.diff.companion, False))
