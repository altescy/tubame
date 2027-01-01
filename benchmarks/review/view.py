"""One review surface: queue, numbered patch and keyboard actions."""

from typing import Never

from tubame.builtin.layout import HStack, VStack, ZStack
from tubame.builtin.shortcuts import ShortcutBar
from tubame.builtin.widgets import Badge, Button, ButtonVariant, Dialog, Panel, ProgressBar, Rule, TextField
from tubame.core import (
    Child,
    ControlState,
    Group,
    KeyCode,
    LazyVStack,
    Palette,
    Plan,
    Pressable,
    PressableRows,
    Proposal,
    ScrollView,
    Size,
    Slot,
    Span,
    Style,
    Text,
    View,
)
from tubame.core.layout import Stack

from .model import Action, Edge, Model, Move, Msg, Open, Query, file_id
from .records import Hunk
from .ui import heading


def columns(p: Proposal, children: tuple[Child, ...]) -> Plan:
    """Keep the whole patch width on a small terminal."""
    width = 80 if p.width is None else p.width
    side = min(width // 3, 38) if width >= 88 else 0
    body = Proposal(width - side, p.height)
    height = children[1].measure(body).height
    return Plan(Size(width, height), (Slot(0, 0, Proposal(side, height)), Slot(side, 0, body)))


def mark(m: Model, h: Hunk) -> str:
    if h.blocked:
        return "?"
    if h.key in m.marks.done:
        return "x"
    return "!" if h.key in m.marks.flagged else " "


def queue(m: Model) -> View[Open]:
    """One stable target per file; the session owns its visible range."""
    hunks = m.snapshot.hunks
    files = m.snapshot.files

    def row(bounds: tuple[int, int], _: ControlState) -> View[Never]:
        start, end = bounds
        changes = hunks[start:end]
        h = changes[0]
        checked = sum(change.key in m.marks.done for change in changes)
        selected = start <= m.index < end
        flag = "!" if any(change.key in m.marks.flagged for change in changes) else " "
        prefix = f"{'›' if selected else ' '} {h.side[0]}{flag} {checked}/{len(changes)}  "
        style = (
            Style(foreground=Palette.primary, bold=True, reverse=True)
            if selected
            else Style(dim=checked == len(changes))
        )
        return Text(prefix + h.path.rsplit("/", 1)[-1]).frame(height=1).expand().style(style)

    rows = PressableRows(
        files, key=lambda bounds: file_id(hunks[bounds[0]]), content=row, on_press=lambda bounds: Open(bounds[0])
    )
    return ScrollView(rows, height=80).scope("files").background(Palette.surface)


def toolbar(p: Proposal, children: tuple[Child, ...]) -> Plan:
    """Keep the action labels intact before adding keyboard hints alongside."""
    wide = p.width is None or p.width >= 88
    return Stack("x" if wide else "y", gap=2 if wide else 0)(p, children)


def screen(p: Proposal, children: tuple[Child, ...]) -> Plan:
    """Reserve space for commands before allocating the scrolling body."""
    width = 80 if p.width is None else p.width
    height = 6 if p.height is None else p.height
    top = children[0].measure(Proposal(width, height)).height
    bottom = children[2].measure(Proposal(width, height - top)).height
    margin = 1 if height - top - bottom >= 15 else 0
    return Plan(
        Size(width, height),
        (
            Slot(0, 0, Proposal(width, top)),
            Slot(0, top, Proposal(width, height - top - bottom - margin)),
            Slot(0, height - bottom, Proposal(width, bottom)),
        ),
    )


def patch(h: Hunk) -> View[Never]:
    numbers: list[str] = []
    old, new = h.old, h.new
    for line in h.lines:
        if line.startswith("-") and old:
            numbers.append(str(old))
            old += 1
        elif line.startswith(("+", " ")) and new:
            numbers.append(str(new))
            new += 1
            if line.startswith(" "):
                old += 1
        else:
            numbers.append("")
    digits = max(3, len(str(max(old, new))))

    def row(i: int) -> View[Never]:
        line = h.lines[i]
        color = Palette.success if line.startswith("+") else Palette.error if line.startswith("-") else None
        label = " " + numbers[i].rjust(digits) + " │ "
        return Text(
            Span(label, Style(foreground=Palette.muted)),
            Span(line, Style(foreground=color)),
        ).expand()

    rows = LazyVStack(len(h.lines), content=row)
    return ScrollView(rows, height=80).scope(h.key)


def search(m: Model) -> View[Msg]:
    matches = m.matches()
    start = max(0, m.choice - 2)

    def row(k: int) -> View[Open]:
        h = m.snapshot.hunks[matches[k]]
        caption = (
            Text(f"{'›' if k == m.choice else ' '} {mark(m, h)}  {h.side:<7}  {h.path} :{h.new or h.old}")
            .frame(height=1)
            .expand()
        )
        return Pressable(str(k), caption, on_press=Open(matches[k])).style(
            Style(reverse=True, foreground=Palette.primary) if k == m.choice else Style(),
            focused=Style(underline=True),
        )

    field = (
        TextField("path", m.query or "", label="Path: ", on_change=Query)
        .bind(KeyCode.DOWN, Move(1), priority=True)
        .bind(KeyCode.UP, Move(-1), priority=True)
        .bind(KeyCode.ENTER, Action.ACCEPT, priority=True)
    )
    body = VStack(
        field,
        Rule(),
        *(row(k) for k in range(start, min(start + 7, len(matches)))),
        Text(""),
        Text(f"{len(matches)} changes   ↑↓ move   Enter open").foreground(Palette.muted)
        if matches
        else Text("No matching path. Esc to return.").foreground(Palette.warning),
    ).frame(max_width=72)
    return Dialog("find", body, title="Find change", on_dismiss=Action.CLOSE, padding=1)


HELP = """j k / ↑ ↓       Move by line
PgUp / PgDn     Move one page
n p / → ←       Next / previous change
[ ]             Previous / next file
/               Find a path
Space           Check and advance / reopen
f               Flag or unflag for later
b               Jump to next flag
Tab             Next pending change
u               Undo last decision
r               Reload Git changes
q               Save decisions and quit

Esc closes this guide."""


def view(m: Model) -> View[Msg]:
    count = len(m.snapshot.hunks)
    done = len(m.marks.done)
    h = m.current
    header = heading(
        "STAGED" if m.snapshot.staged_only else "REVIEW",
        f"{done}/{count} checked   {len(m.marks.flagged)} flagged",
        m.snapshot.branch,
    )
    top = VStack(
        header,
        HStack(
            Text(f" {len(m.snapshot.files)} {'file' if len(m.snapshot.files) == 1 else 'files'}").foreground(
                Palette.muted
            ),
            ProgressBar(done / count, color=Palette.success).expand(),
            Text(f"{done / count:.0%} ").foreground(Palette.success).bold(),
            gap=2,
        )
        if count
        else Rule(),
    )
    body: View[Msg]
    if h is None:
        body = Panel(
            VStack(
                Text("No staged changes" if m.snapshot.staged_only else "Working tree clean").bold(),
                Text(
                    "Stage changes and press r to reload."
                    if m.snapshot.staged_only
                    else "Make a change, then press r to reload."
                ).foreground(Palette.muted),
                gap=1,
            ),
            title="Review queue",
            padding=1,
        )
    else:
        state = (
            "Skipped"
            if h.blocked
            else "Checked"
            if h.key in m.marks.done
            else "Flagged"
            if h.key in m.marks.flagged
            else "Pending"
        )
        color = (
            Palette.warning
            if state in ("Skipped", "Flagged")
            else Palette.success
            if state == "Checked"
            else Palette.secondary
        )
        title = HStack(Badge(h.side, color=color), Text(f"  {h.path}").bold().expand())
        detail = Text(f"{m.index + 1}/{count}  {state}   {h.title}").foreground(color).frame(max_height=2)
        top = VStack(
            top,
            title,
            Group(columns, Text("     Done   File").bold().foreground(Palette.secondary).frame(height=1), detail),
        )
        body = Group(columns, queue(m), patch(h))
    if h is None:
        actions = HStack(
            Button("reload", "r Reload", on_press=Action.REFRESH, variant=ButtonVariant.primary),
            Button("help", "? Help", on_press=Action.HELP),
            gap=1,
        )
        hints = ShortcutBar(("q", "quit"))
    else:
        check = "reopen" if h.key in m.marks.done else "check"
        flag = "unflag" if h.key in m.marks.flagged else "flag"
        actions = HStack(
            Button("check", "Space " + check, on_press=Action.CHECK, variant=ButtonVariant.primary).disabled(h.blocked),
            Button("flag", "f " + flag, on_press=Action.FLAG).disabled(h.blocked),
            Button("find", "/ find", on_press=Action.SEARCH),
            gap=1,
        )
        hints = ShortcutBar(("n", "next"), ("?", "help"), ("u", "undo"), ("r", "reload"), ("q", "quit"))
    footer: View[Msg] = Group(toolbar, actions, hints.expand())
    if m.busy or m.status:
        color = Palette.success if m.status == "All reviewed" else Palette.warning
        status = Text("Refreshing…" if m.busy else m.status).foreground(color).frame(height=1)
        footer = VStack(status, footer)

    main = Group(screen, top, body, footer)
    bindings: dict[str | KeyCode, Msg] = {
        "q": Action.QUIT,
        "?": Action.HELP,
        "/": Action.SEARCH,
        "r": Action.REFRESH,
        "n": Action.NEXT,
        "p": Action.PREVIOUS,
        KeyCode.RIGHT: Action.NEXT,
        KeyCode.LEFT: Action.PREVIOUS,
        "[": Action.PREVIOUS_FILE,
        "]": Action.NEXT_FILE,
        " ": Action.CHECK,
        "f": Action.FLAG,
        "b": Action.FLAGGED,
        "u": Action.UNDO,
        KeyCode.TAB: Action.PENDING,
        KeyCode.ESCAPE: Action.CLOSE,
        "j": Move(1),
        "k": Move(-1),
        KeyCode.UP: Move(-1),
        KeyCode.DOWN: Move(1),
        KeyCode.PAGE_UP: Edge("page_up"),
        KeyCode.PAGE_DOWN: Edge("page_down"),
        KeyCode.HOME: Edge("start"),
        KeyCode.END: Edge("end"),
    }
    for key, msg in bindings.items():
        main = main.bind(key, msg, priority=True)
    if m.query is not None:
        return ZStack(main, search(m))
    if m.help:
        return ZStack(
            main,
            Dialog(
                "help",
                VStack(Text(HELP), Button("close", "Back to review", on_press=Action.CLOSE), gap=1),
                title="Review keys",
                on_dismiss=Action.CLOSE,
                padding=1,
            ),
        )
    return main
