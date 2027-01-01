"""Define contextual shortcuts once for both dispatch and the shortcut bar."""

from tubame.builtin.shortcuts import Binding
from tubame.core import KeyCode

from gitstage.dialogs.merge import Resolve
from gitstage.messages import Action, History, Msg, Open, Select
from gitstage.model import Model
from gitstage.repository import records


def shortcuts(m: Model) -> tuple[Binding[Msg], ...]:
    keys = panel_keys(m)
    if m.tab == "files" and m.pick and m.review is None:
        return (*keys, Binding("t", "tree", Action.TREE), Binding("e", "edit", Action.EDIT))
    return keys


def panel_keys(m: Model) -> tuple[Binding[Msg], ...]:
    """Keep file-wide actions out of the hunk review keymap."""
    match m.tab:
        case "files":
            if m.on_conflict:
                if m.diff and m.diff.conflict and m.diff.conflict.blocks:
                    return (
                        Binding(KeyCode.ENTER, "resolve", Resolve.OPEN),
                        Binding(" ", "mark resolved", Action.ACTIVATE),
                    )
                return (Binding(" ", "mark resolved", Action.ACTIVATE), Binding("r", "reload", Action.REFRESH))
            if m.selection is not None:
                label = "unstage" if m.pick and m.pick[0] == records.STAGED else "stage"
                return (
                    Binding(" ", label, Action.ACTIVATE),
                    Binding("v", "range", m.selection.extend()),
                    Binding(KeyCode.ESCAPE, "back to hunk", Action.CLOSE),
                )
            if m.hunk is not None:
                label = "unstage hunk" if m.pick and m.pick[0] == records.STAGED else "stage hunk"
                return (
                    Binding(" ", label, Action.ACTIVATE),
                    Binding(KeyCode.ENTER, "lines", Action.LINES),
                    Binding("[", "previous", Action.PREV_HUNK),
                    Binding("]", "next", Action.NEXT_HUNK),
                    Binding(KeyCode.ESCAPE, "back to file", Action.CLOSE),
                )
            swap: tuple[Binding[Msg], ...] = ()
            if m.diff is not None and (other := m.diff.companion) is not None:
                swap = (Binding("s", "swap", Select(other.kind, other.name)),)
            return (
                *swap,
                Binding(" ", "stage/unstage", Action.ACTIVATE),
                Binding(KeyCode.ENTER, "hunks", Action.REVIEW),
                Binding("a", "toggle all", Action.ALL),
                Binding("c", "commit", Action.COMMIT),
            )
        case "branches":
            return (
                Binding(" ", "checkout", Action.ACTIVATE),
                Binding("n", "new branch", Action.NEW),
                Binding("d", "delete", Action.DELETE),
            )
        case "commits":
            if m.opened is not None:
                return (Binding(KeyCode.ESCAPE, "back to log", Action.CLOSE),)
            if not m.pick:
                return ()
            return (
                Binding(KeyCode.ENTER, "files", Open(m.pick[1])),
                Binding("i", "rebase", History.PLAN),
                *((Binding("e", "reword", History.REWORD),) if m.pick[1] == m.snapshot.commits[0].sha else ()),
                Binding("n", "branch here", Action.NEW),
                Binding(" ", "soft reset", Action.ACTIVATE),
            )
        case "stash":
            return (
                Binding(" ", "pop", Action.ACTIVATE),
                Binding("n", "new stash", Action.NEW),
                Binding("d", "drop", Action.DELETE),
            )
