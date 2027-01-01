"""Follow a local UTF-8 log, with a bounded history and severity filter."""

import argparse
import asyncio
import os
import re
import stat
import sys
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from enum import Enum, auto
from pathlib import Path
from typing import assert_never

from tubame.builtin.content import Markdown, Sparkline, Spinner
from tubame.builtin.layout import HStack, VStack
from tubame.builtin.widgets import Badge, Button, ButtonVariant, Panel
from tubame.core import (
    App,
    Done,
    FullScreen,
    Inline,
    KeyCode,
    LogView,
    Palette,
    RichText,
    Span,
    Style,
    Subscription,
    Text,
    Transition,
    View,
    none,
    stream,
)

WINDOW = 65536
HISTORY = 200
SEVERITY = re.compile(r"\b(ERROR|FATAL|CRITICAL|WARN(?:ING)?)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Cursor:
    device: int
    inode: int
    offset: int


@dataclass(frozen=True, slots=True)
class Batch:
    cursor: Cursor
    entries: tuple[str, ...]
    reset: bool


@dataclass(frozen=True, slots=True)
class Failure:
    message: str


def read_batch(path: Path, previous: Cursor | None) -> Batch:
    """Read a bounded suffix. Re-read partial lines after the next append."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise OSError("expected a regular file")
        size = info.st_size
        reset = (
            previous is None
            or (previous.device, previous.inode) != (info.st_dev, info.st_ino)
            or previous.offset > size
        )
        start = 0 if reset or previous is None else previous.offset
        offset = max(start, size - WINDOW)
        data = os.pread(fd, size - offset, offset)
        if offset > start and os.pread(fd, 1, offset - 1) != b"\n":
            # A partial oldest record may begin inside a UTF-8 sequence.
            boundary = data.find(b"\n") + 1
            data = data[boundary:] if boundary else b""
            offset += boundary
        complete = data[: data.rfind(b"\n") + 1]
        cursor = Cursor(info.st_dev, info.st_ino, offset + len(complete))
        lines = tuple(line.rstrip(b"\r").decode("utf-8", errors="replace") for line in complete.split(b"\n")[:-1])
        return Batch(cursor, lines, reset)
    finally:
        os.close(fd)


async def follow(path: Path, cursor: Cursor | None) -> AsyncIterator[Batch | Failure]:
    while True:
        try:
            batch = await asyncio.to_thread(read_batch, path, cursor)
        except OSError as exc:
            yield Failure(str(exc))
        else:
            cursor = batch.cursor
            yield batch
        await asyncio.sleep(0.5)


class Action(Enum):
    PAUSE = auto()
    FILTER = auto()
    HELP = auto()
    QUIT = auto()


type Msg = Batch | Failure | Action


@dataclass(frozen=True, slots=True)
class Model:
    path: Path
    cursor: Cursor | None = None
    entries: tuple[str, ...] = ()
    activity: tuple[int, ...] = ()
    tick: int = 0
    paused: bool = False
    problems: bool = False
    help: bool = False
    error: str = ""


def subscriptions(m: Model) -> tuple[Subscription[Msg], ...]:
    if m.paused:
        return ()
    path, cursor = m.path, m.cursor
    return (stream("log", lambda: follow(path, cursor), revision=path),)


def update(m: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case Batch(cursor, entries, reset):
            history = () if reset else m.entries
            activity = () if reset else m.activity
            return replace(
                m,
                cursor=cursor,
                entries=(history + entries)[-HISTORY:],
                activity=(*activity[-59:], len(entries)),
                tick=m.tick + 1,
                error="",
            ), none()
        case Failure(message):
            return replace(m, error=message), none()
        case Action.PAUSE:
            return replace(m, paused=not m.paused), none()
        case Action.FILTER:
            return replace(m, problems=not m.problems), none()
        case Action.HELP:
            return replace(m, help=not m.help), none()
        case Action.QUIT:
            return Done(m)
        case _:
            assert_never(msg)


def severity(line: str) -> str:
    match = SEVERITY.search(line)
    if match is None:
        return "Other"
    return "Warn" if match[0].lower().startswith("warn") else "Error"


HELP = """# Log watch
- **Space** pauses or resumes reading.
- **f** shows warnings and errors only.
- **?** toggles this page.
- **q** exits.

The totals count the last 200 records.
The sparkline tracks new lines per poll.
> Only complete lines are displayed."""


def view(m: Model) -> View[Msg]:
    if m.help:
        body = VStack(Markdown(HELP), Button("back", "Back to log", on_press=Action.HELP), gap=1)
    else:
        rows = [(severity(line), line) for line in m.entries]
        counts = Counter(level for level, _ in rows)
        colors = {"Error": Palette.error, "Warn": Palette.warning, "Other": Palette.foreground}
        entries = tuple(
            RichText(Span(line, Style(foreground=colors[level])))
            for level, line in rows
            if not m.problems or level != "Other"
        )
        title = "Warnings and errors" if m.problems else "Recent lines"
        empty = "No warnings or errors. Press f to show all." if m.problems else "Waiting for complete lines…"
        history = (
            LogView(entries, height=7, limit=HISTORY)
            if entries
            else Text(empty).foreground(Palette.muted).frame(height=7)
        )
        body = VStack(
            HStack(
                Badge("Paused", color=Palette.warning) if m.paused else Spinner(m.tick),
                Text("Log watch").bold(),
                Text(m.path.name).foreground(Palette.muted).frame(height=1),
                gap=1,
            ),
            Text(""),
            Text(
                *(
                    Span(f"{level} {counts[level]}   ", Style(foreground=color, bold=True))
                    for level, color in colors.items()
                )
            ),
            HStack(Text("New lines  "), Sparkline(m.activity).expand()),
            Text(""),
            Panel(history.expand(), title=title),
            Text(""),
            HStack(
                Button(
                    "pause", "Resume" if m.paused else "Pause", on_press=Action.PAUSE, variant=ButtonVariant.primary
                ),
                Button("filter", "Show all" if m.problems else "Issues only", on_press=Action.FILTER),
                Button("help", "Help", on_press=Action.HELP),
                gap=1,
            ),
            Text(m.error).foreground(Palette.error).frame(height=1)
            if m.error
            else Text(
                Span("Space", Style(foreground=Palette.primary, bold=True)),
                " resume" if m.paused else " pause",
                "  f all" if m.problems else "  f filter",
                "  ? help  q quit",
            ),
        )

    return (
        body.bind(" ", Action.PAUSE)
        .bind("f", Action.FILTER)
        .bind("?", Action.HELP)
        .bind("q", Action.QUIT)
        .bind(KeyCode.ESCAPE, Action.QUIT)
    )


def application(path: Path) -> App[Model, Msg]:
    return App(initial=Model(path), view=view, update=update, subscriptions=subscriptions)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    try:
        application(Path(args.file)).run(FullScreen(mouse=True) if args.full else Inline(keep=False))
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, EOFError) as exc:
        print(f"log_watch: {str(exc)!r}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
