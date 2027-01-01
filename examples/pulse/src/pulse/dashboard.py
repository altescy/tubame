"""Inspect disk capacity and large files in one directory without modifying them."""

import argparse
import asyncio
import heapq
import os
import shutil
import stat
import sys
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Never, assert_never

from tubame.builtin.effects import attempt
from tubame.builtin.layout import Grid, HStack, VStack
from tubame.builtin.widgets import Badge, Button, ButtonVariant, Panel, ProgressBar, Rule
from tubame.core import (
    App,
    Color,
    ColorDepth,
    Done,
    FullScreen,
    Inline,
    Palette,
    Spacer,
    Span,
    Style,
    Text,
    Theme,
    Transition,
    View,
    none,
)

DARK = Theme(
    foreground=Color.hex("#E2E8F0"),
    background=Color.hex("#0B1120"),
    surface=Color.hex("#15243B"),
    primary=Color.hex("#5EEAD4"),
    secondary=Color.hex("#C4B5FD"),
    muted=Color.hex("#64748B"),
    success=Color.hex("#86EFAC"),
    warning=Color.hex("#FCD34D"),
    error=Color.hex("#FDA4AF"),
)
LIGHT = Theme(
    foreground=Color.hex("#172554"),
    background=Color.hex("#F8FAFC"),
    surface=Color.hex("#E2E8F0"),
    primary=Color.hex("#075985"),
    secondary=Color.hex("#6B21A8"),
    muted=Color.hex("#64748B"),
    success=Color.hex("#166534"),
    warning=Color.hex("#92400E"),
    error=Color.hex("#991B1B"),
)


@dataclass(frozen=True)
class Entry:
    name: str
    size: int


@dataclass(frozen=True)
class Reading:
    total: int
    used: int
    free: int
    files: int
    skipped: int
    largest: tuple[Entry, ...]
    time: str


def measure(root: Path) -> Reading:
    """Use bounded memory regardless of directory size. Never follow file links."""
    usage = shutil.disk_usage(root)
    count = skipped = 0
    largest: list[tuple[int, str]] = []
    with os.scandir(root) as entries:
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                skipped += 1
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            count += 1
            heapq.heappush(largest, (info.st_size, entry.name))
            if len(largest) > 5:
                heapq.heappop(largest)
    top = tuple(Entry(name, size) for size, name in sorted(largest, reverse=True))
    return Reading(usage.total, usage.used, usage.free, count, skipped, top, datetime.now().strftime("%H:%M:%S"))


def label(text: str) -> str:
    return text if text.isprintable() else repr(text)


def amount(n: int) -> str:
    value = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024:
            return f"{n} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} PiB"


@dataclass(frozen=True)
class Model:
    root: Path
    reading: Reading
    busy: bool = False
    error: str = ""


class Action(Enum):
    REFRESH = auto()
    CLOSE = auto()


@dataclass(frozen=True)
class Failed:
    reason: str


type Msg = Action | Reading | Failed


def update(m: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case Action.CLOSE:
            return Done(m)
        case Action.REFRESH:
            if m.busy:
                return m, none()
            return replace(m, busy=True, error=""), attempt(
                lambda: asyncio.to_thread(measure, m.root),
                catch=OSError,
                success=lambda reading: reading,
                failure=lambda exc: Failed(label(str(exc))),
            )
        case Reading():
            return replace(m, reading=msg, busy=False, error=""), none()
        case Failed(reason):
            return replace(m, error=reason, busy=False), none()
        case _:
            assert_never(msg)


def capacity(r: Reading) -> View[Never]:
    ratio = min(1, max(0, r.used / r.total)) if r.total else 0
    accent = Palette.error if ratio >= 0.95 else Palette.warning if ratio >= 0.8 else Palette.success
    return Panel(
        VStack(
            HStack(
                Text(Span(" Used  "), Span(amount(r.used), Style(bold=True))),
                Spacer(),
                Text(f"{ratio:.1%} ").foreground(accent).bold(),
            ),
            ProgressBar(ratio, color=accent),
            HStack(Text(f" Free  {amount(r.free)}"), Spacer(), Text(f"Total  {amount(r.total)} ")),
        ),
        title="File system",
    ).background(Palette.surface)


def largest_files(r: Reading) -> View[Never]:
    def row(rank: int, entry: Entry) -> View[Never]:
        return HStack(
            Text(f" {rank:02d}").foreground(Palette.secondary),
            Text(label(entry.name)),
            Spacer(),
            Text(f"{amount(entry.size)} ").bold(),
            gap=1,
        )

    return Panel(
        VStack(
            *(row(i, e) for i, e in enumerate(r.largest, 1)),
            Text(" No regular files") if not r.largest else Rule(),
            Text(f" {r.files} files  /  {r.skipped} skipped").dim(),
        ),
        title="Largest files here",
        style=Style(foreground=Palette.secondary),
    )


def view(m: Model, *, embedded: bool = False) -> View[Msg]:
    status = (
        Badge("STALE", color=Palette.error)
        if m.error
        else Badge("UPDATING", color=Palette.warning)
        if m.busy
        else Badge("READY", color=Palette.success)
    )
    return VStack(
        HStack(Text(" Disk usage").bold(), Spacer(), Text(m.reading.time).foreground(Palette.muted), status, gap=1),
        Text(label(str(m.root))).foreground(Palette.secondary).frame(height=1),
        Text(""),
        Grid(capacity(m.reading), largest_files(m.reading), min_width=38, gap=1),
        Text(m.error).foreground(Palette.error).frame(height=1) if m.error else Text(""),
        HStack(
            Button(
                "refresh", "Refreshing" if m.busy else "Refresh", on_press=Action.REFRESH, variant=ButtonVariant.primary
            ),
            Button("close", "Quit Pulse" if embedded else "Close", on_press=Action.CLOSE),
            gap=2,
        ),
        Text("r refresh   Tab move   Enter select").foreground(Palette.muted),
    ).bind("r", Action.REFRESH)


@dataclass
class Options:
    directory: Path = Path(".")
    light: bool = False
    full: bool = False
    mono: bool = False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=Path("."))
    parser.add_argument("--full", action="store_true", help="use the alternate screen")
    parser.add_argument("--light", action="store_true", help="use a light theme")
    parser.add_argument("--mono", action="store_true", help="disable color and attributes")
    opts = parser.parse_args(namespace=Options())
    try:
        root = opts.directory.resolve()
        initial = Model(root, measure(root))
        app = App(
            initial=initial,
            view=view,
            update=update,
            theme=LIGHT if opts.light else DARK,
            color_depth=ColorDepth.MONO if opts.mono else None,
        )
        app.run(FullScreen(mouse=True) if opts.full else Inline())
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError, EOFError) as exc:
        print(f"dashboard: {label(str(exc))}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
