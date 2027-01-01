"""Commit graph and file drill-down."""

from typing import Never

from tubame.builtin.layout import HStack, VStack
from tubame.core import ControlState, Palette, PressableRows, Span, Style, Text, View

from gitstage.messages import Msg, Select
from gitstage.model import Model, file_ident
from gitstage.panels.shared import empty
from gitstage.repository.records import Commit, FileChange


def accent(status: str) -> Palette:
    """One semantic color per change kind."""
    if status in ("A", "?"):
        return Palette.success
    if status == "D":
        return Palette.error
    if status == "M":
        return Palette.warning
    return Palette.secondary


def commit_rows(m: Model) -> View[Msg]:
    """Connector lines share their commit's hit area and never take focus."""

    def content(commit: Commit, _: ControlState) -> View[Never]:
        selected = m.pick == ("commit", commit.sha)
        lane = Style(foreground=Palette.secondary)
        row = (
            Text(
                Span(f" {commit.graph}", lane),
                Span(commit.sha, Style(foreground=Palette.warning, bold=True)),
                Span(f" {commit.subject}"),
            )
            .style(Style(reverse=selected))
            .frame(height=1)
            .expand()
        )
        if not commit.connectors:
            return row
        return VStack(row, *(Text(Span(f" {line}", lane)).frame(height=1) for line in commit.connectors))

    return PressableRows(
        m.snapshot.commits,
        key=lambda commit: commit.sha,
        content=content,
        on_press=lambda commit: Select("commit", commit.sha),
    )


def file_rows(m: Model, sha: str) -> View[Select]:
    """One keyed row per file the opened commit touched."""

    def content(file: FileChange, _: ControlState) -> View[Never]:
        ident = file_ident(sha, file.path)
        selected = m.pick == ("file", ident)
        key = Style(foreground=accent(file.status), bold=True)
        row = Text(
            Span(f" {'›' if selected else ' '} ", Style(bold=True) if selected else Style()),
            Span(file.status, key),
            Span(f" {file.path}"),
        )
        if selected:
            row = row.style(Style(reverse=True))
        return row.frame(height=1).expand()

    return PressableRows(
        m.files or (),
        key=lambda file: file_ident(sha, file.path),
        content=content,
        on_press=lambda file: Select("file", file_ident(sha, file.path)),
    )


def opened_head(m: Model, sha: str) -> View[Never]:
    """The opened commit, above the files it touched."""
    commit = next((item for item in m.snapshot.commits if item.sha == sha), None)
    subject = commit.subject if commit else ""
    return (
        HStack(
            Text(f" {sha} ").bold(),
            Text(subject).foreground(Palette.muted),
        )
        .frame(height=1)
        .expand()
    )


def commits_body(m: Model) -> View[Msg]:
    """The log, or the files of the commit opened from it."""
    sha = m.opened
    if sha is None:
        return commit_rows(m) if m.snapshot.commits else empty("No commits yet")
    files = m.files
    if files is None:
        return empty("Loading…")
    if not files:
        return empty("No files in this commit")
    return VStack(opened_head(m, sha), file_rows(m, sha))
