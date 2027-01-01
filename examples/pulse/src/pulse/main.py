"""Combine three independent data sources in one monitoring session."""

import argparse
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Never

from tubame.builtin.content import Sparkline
from tubame.builtin.layout import HStack, VStack
from tubame.builtin.shortcuts import ShortcutBar
from tubame.builtin.widgets import Badge, Button, ButtonVariant, Choice, Panel, ProgressBar, Tabs
from tubame.core import (
    App,
    Child,
    Done,
    FullScreen,
    Group,
    Inline,
    KeyCode,
    Palette,
    Plan,
    Proposal,
    Scope,
    Spacer,
    Subscription,
    Text,
    Theme,
    Transition,
    View,
    request_focus,
)
from tubame.core.layout import Stack, Tracks

from . import dashboard as disk
from . import log_watch as logs
from . import monitor as host
from .ui import heading

PAGES = ("Host", "Storage", "Logs")


@dataclass(frozen=True)
class Model:
    host: host.Model
    disk: disk.Model
    logs: logs.Model
    page: int = 0


@dataclass(frozen=True)
class Host:
    value: host.Msg


@dataclass(frozen=True)
class Storage:
    value: disk.Msg


@dataclass(frozen=True)
class Log:
    value: logs.Msg


HOST = Scope("host", Host)
STORAGE = Scope("disk", Storage)
LOGS = Scope("logs", Log)

type Msg = Host | Storage | Log | int


def update(m: Model, msg: Msg) -> Transition[Model, Msg]:
    """Route a child command back through its scope. Closing any child exits Pulse."""
    match msg:
        case int(page):
            return replace(m, page=page), request_focus("pages", str(page))
        case Host(value):
            result = host.update(m.host, value)
            if isinstance(result, Done):
                return Done(m)
            child, command = result
            return replace(m, host=child), HOST(command)
        case Storage(value):
            result = disk.update(m.disk, value)
            if isinstance(result, Done):
                return Done(m)
            child, command = result
            return replace(m, disk=child), STORAGE(command)
        case Log(value):
            result = logs.update(m.logs, value)
            if isinstance(result, Done):
                return Done(m)
            child, command = result
            return replace(m, logs=child), LOGS(command)


def subscriptions(m: Model) -> tuple[Subscription[Msg], ...]:
    return (
        *HOST.subscriptions(host.subscriptions(m.host)),
        *LOGS.subscriptions(logs.subscriptions(m.logs)),
    )


def metrics(p: Proposal, children: tuple[Child, ...]) -> Plan:
    """Separate adjacent cards while keeping all three visible at 40 by 24."""
    return Tracks(min_width=24, gap=1 if p.width is None or p.width >= 49 else 0)(p, children)


def sections(p: Proposal, children: tuple[Child, ...]) -> Plan:
    """Use blank lines when the storage panels and metric cards fit on a row."""
    return Stack("y", gap=1 if p.width is None or p.width >= 77 else 0)(p, children)


def overview(m: host.Model) -> View[host.Msg]:
    """Render the live session as comparable cards, even before the first reading."""
    sample = m.latest

    def metric(title: str, value: float | None, detail: str, color: Palette) -> View[Never]:
        return Panel(
            VStack(
                Text("  —" if value is None else f"  {value:.1%}").bold().foreground(color),
                ProgressBar(min(1, value or 0), color=color),
                Text("  " + detail).frame(height=1),
            ),
            title=title,
        ).background(Palette.surface)

    def free(title: str, available: int, total: int, color: Palette) -> View[Never]:
        detail = f"{disk.amount(available)} / {disk.amount(total)}" if total else "Waiting for data"
        return metric(title, available / total if total else None, detail, color)

    status = "Paused" if m.paused else "Live"
    cpu = metric("CPU busy", m.cpu, "Across all cores" if m.cpu is not None else "Sampling", Palette.primary)
    ram = free(
        "RAM free", sample.counters.free if sample else 0, sample.counters.ram if sample else 0, Palette.secondary
    )
    space = free("Disk free", sample.available if sample else 0, sample.capacity if sample else 0, Palette.success)
    trend = Sparkline(m.history) if m.history else Text("Waiting for two samples").foreground(Palette.muted)
    return Group(
        sections,
        HStack(
            Badge(status, color=Palette.warning if m.paused else Palette.success),
            Text("System monitor").bold(),
            Spacer(),
            Text(f"Every {m.seconds:g}s"),
            gap=1,
        ),
        Group(metrics, cpu, ram, space),
        HStack(Text(" CPU trend  ").bold(), trend.expand()),
        Text(m.error).foreground(Palette.error).frame(height=1)
        if m.error
        else Text(f"{sample.time if sample else '--:--:--'}   {m.path}").foreground(Palette.muted).frame(height=1),
        HStack(
            Button(
                "pause", "Resume" if m.paused else "Pause", on_press=host.Action.PAUSE, variant=ButtonVariant.primary
            ),
            Button("speed", "Change interval", on_press=host.Action.SPEED),
            gap=2,
        ),
        ShortcutBar(("Space", "resume" if m.paused else "pause"), ("s", "speed"), ("q", "quit")),
    )


def view(m: Model) -> View[Msg]:
    if m.page == 0:
        body = HOST(overview(m.host))
    elif m.page == 1:
        body = STORAGE(disk.view(m.disk, embedded=True))
    else:
        body = LOGS(logs.view(m.logs))
    tabs: View[Msg] = Tabs(
        "pages", [Choice(str(i), f"{i + 1} {name}", i) for i, name in enumerate(PAGES)], m.page, on_change=int
    )
    if m.page == 0:
        tabs = tabs.bind(" ", Host(host.Action.PAUSE), priority=True)
    elif m.page == 2:
        tabs = tabs.bind(" ", Log(logs.Action.PAUSE), priority=True)
    page = Group(
        sections,
        heading("PULSE", "Activity", f"{m.host.count} samples  /  {len(m.logs.entries)} lines"),
        tabs,
        body,
    )
    if m.page == 0:
        page = page.bind("s", Host(host.Action.SPEED))
    elif m.page == 1:
        page = page.bind("r", Storage(disk.Action.REFRESH))
    elif m.page == 2:
        page = page.bind("f", Log(logs.Action.FILTER)).bind("?", Log(logs.Action.HELP))
    for i in range(3):
        page = page.bind(str(i + 1), i)
    return page.bind("q", Host(host.Action.QUIT), priority=True).bind(
        KeyCode.ESCAPE, Host(host.Action.QUIT), priority=True
    )


def application(root: Path, path: Path) -> App[Model, Msg]:
    initial = Model(host.Model(root), disk.Model(root, disk.measure(root)), logs.Model(path))
    return App(initial=initial, view=view, update=update, subscriptions=subscriptions, theme=Theme.dark())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--log", type=Path, default=Path(__file__).with_name("sample.log.txt"))
    parser.add_argument("--inline", action="store_true")
    args = parser.parse_args()
    try:
        app = application(args.directory.resolve(), args.log)
        if args.inline:
            replace(app, theme=Theme()).run(Inline(keep=False))
        else:
            app.run(FullScreen(mouse=True))
    except OSError as error:
        parser.error(str(error))
