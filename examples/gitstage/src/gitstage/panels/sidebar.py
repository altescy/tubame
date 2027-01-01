"""Status and independently scrolling lists."""

import os
from typing import Never

from tubame.core import ControlState, Palette, PressableRows, ScrollView, Span, Style, Text, View

from gitstage.messages import Msg, Select
from gitstage.model import FILES, SIDE, Model, Tab
from gitstage.panels.commits import commits_body
from gitstage.panels.files import files_body
from gitstage.panels.shared import empty, outline
from gitstage.repository import cli
from gitstage.repository.records import Branch, Stash


def branch_rows(m: Model) -> View[Select]:
    """One keyed row per local branch, newest first."""

    def content(branch: Branch, _: ControlState) -> View[Never]:
        selected = m.pick == ("branch", branch.name)
        marker = "✓" if branch.current else " "
        detail = branch.track or branch.upstream or branch.date
        row = Text(
            Span(f" {marker} ", Style(bold=True) if selected else Style()),
            Span(branch.name, Style(foreground=Palette.success, bold=branch.current)),
            Span(f" {detail}", Style(foreground=Palette.muted)),
        )
        if selected:
            row = row.style(Style(reverse=True))
        return row.frame(height=1).expand()

    return PressableRows(
        m.snapshot.branches,
        key=lambda branch: branch.name,
        content=content,
        on_press=lambda branch: Select("branch", branch.name),
    )


def stash_rows(m: Model) -> View[Select]:
    """One keyed row per stash entry, newest first."""

    def content(stash: Stash, _: ControlState) -> View[Never]:
        selected = m.pick == ("stash", str(stash.index))
        row = Text(
            Span(f" {'›' if selected else ' '} ", Style(bold=True) if selected else Style()),
            Span(f"stash@{{{stash.index}}}: {stash.message}"),
        )
        if selected:
            row = row.style(Style(reverse=True))
        return row.frame(height=1).expand()

    return PressableRows(
        m.snapshot.stashes,
        key=lambda stash: str(stash.index),
        content=content,
        on_press=lambda stash: Select("stash", str(stash.index)),
    )


def status_panel(m: Model) -> View[Msg]:
    s = m.snapshot
    tracking = ""
    if s.upstream:
        tracking = f" ↑{s.ahead} ↓{s.behind}" if s.ahead or s.behind else " ✓"
    body = (
        Text(
            Span(f" {s.branch}", Style(bold=True, foreground=Palette.success)),
            Span(tracking, Style(foreground=Palette.secondary)),
            Span(f"  {cli.display(os.fsencode(m.folder.name))}", Style(foreground=Palette.muted)),
        )
        .frame(height=1)
        .expand()
    )
    return outline(body, "Status", False)


def side_panel(m: Model, tab: Tab) -> View[Msg]:
    """Each panel owns a stable scroll scope even when another panel is active."""
    s = m.snapshot
    body: View[Msg]
    match tab:
        case "files":
            title = f"[1] Files ({s.changed_count})"
            body = files_body(m)
        case "branches":
            title = f"[2] Branches ({len(s.branches)})"
            body = branch_rows(m) if s.branches else empty("No branches")
        case "commits":
            title = "[3] Commit files" if m.opened else "[3] Commits"
            body = commits_body(m)
        case "stash":
            title = f"[4] Stash ({len(s.stashes)})"
            body = stash_rows(m) if s.stashes else empty("No stashes")
    scoped = ScrollView(body, height=80).scope("status" if tab == FILES else tab)
    return outline(scoped, title, m.tab == tab and m.panel == SIDE)
