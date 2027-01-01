"""Compose the workspace, bind its actions and present the active dialog."""

from typing import Never

from tubame.builtin.layout import FitRow
from tubame.builtin.shortcuts import Keymap
from tubame.core import Group, KeyCode, Palette, Span, Style, Text, View

from gitstage.layout import workspace
from gitstage.messages import Action, Edge, Goto, History, Move, Msg
from gitstage.model import BRANCHES, COMMITS, FILES, PANELS, SIDE, STASH, Model
from gitstage.panels.preview import preview
from gitstage.panels.sidebar import side_panel, status_panel
from gitstage.shortcuts import shortcuts

from .dialogs.overlay import overlay

KEY = Style(foreground=Palette.primary, bold=True)


def info(m: Model, keys: Keymap[Msg]) -> View[Never]:
    """The bottom command bar mirrors the active panel's bindings."""
    if m.busy:
        return Text(" Running Git…").foreground(Palette.warning).frame(height=1)
    if m.status:
        return Text(f" {m.status}").bold().frame(height=1)
    if m.tab == FILES and m.pick is None:
        pairs = [("r", "reload"), ("2", "branches"), ("3", "history")]
    elif m.panel != SIDE and m.hunk is None:
        pairs = [("j/k", "scroll"), ("PgUp/Dn", "page"), ("Tab", "back")]
    else:
        pairs = list(keys.hints)
    if m.hunk is None and m.panel == SIDE:
        pairs.insert(2, ("Tab", "diff"))
        pairs.extend([("/", "find"), ("h/l", "panels")])
    if m.snapshot.rebase:
        pairs = [("C", "continue"), ("A", "abort"), *pairs]
    pairs.extend([("z", "restore" if m.zoom else "zoom"), ("?", "help"), ("q", "quit")])
    return Group(FitRow(), *(Text(Span(f" {key}", KEY), Span(f" {label} ")) for key, label in pairs))


def view(m: Model) -> View[Msg]:
    index = PANELS.index(m.tab)
    keys = Keymap(*shortcuts(m))
    main = Group(
        workspace(index + 1, m.panel != SIDE, m.zoom),
        status_panel(m),
        *(side_panel(m, tab) for tab in PANELS),
        preview(m),
        info(m, keys),
    )
    previous = Goto(PANELS[index - 1])
    following = Goto(PANELS[(index + 1) % len(PANELS)])
    bindings: dict[str | KeyCode, Msg] = {
        "1": Goto(FILES),
        "2": Goto(BRANCHES),
        "3": Goto(COMMITS),
        "4": Goto(STASH),
        KeyCode.ENTER: Goto(m.tab),
        " ": Goto(m.tab),
        "q": Action.QUIT,
        "h": previous,
        "l": following,
        KeyCode.LEFT: previous,
        KeyCode.RIGHT: following,
        "z": Action.ZOOM,
        "/": Action.FIND,
        "?": Action.HELP,
        "r": Action.REFRESH,
        "f": Action.FETCH,
        "p": Action.PULL,
        "P": Action.PUSH,
        KeyCode.TAB: Action.SWITCH,
        KeyCode.ESCAPE: Action.CLOSE,
        "j": Move(1),
        "k": Move(-1),
        KeyCode.DOWN: Move(1),
        KeyCode.UP: Move(-1),
        KeyCode.PAGE_UP: Edge("page_up"),
        KeyCode.PAGE_DOWN: Edge("page_down"),
    }
    if m.snapshot.rebase:
        bindings.update({"C": History.CONTINUE, "A": History.ABORT})
    for shortcut in keys.bindings:
        bindings.pop(shortcut.event.value, None)
    main = keys.bind(main, priority=True)
    for key, binding in bindings.items():
        main = main.bind(key, binding, priority=True)
    return overlay(m, main)
