"""Watch host CPU, free physical memory and a filesystem on macOS or Linux."""

import argparse
import asyncio
import ctypes
import os
import shutil
import sys
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Never, assert_never

from tubame.builtin.content import Sparkline
from tubame.builtin.layout import HStack, VStack
from tubame.builtin.widgets import Badge, Panel, ProgressBar
from tubame.core import (
    App,
    Done,
    FlexibleText,
    FullScreen,
    Inline,
    KeyCode,
    Palette,
    Spacer,
    Span,
    Style,
    Subscription,
    Text,
    Transition,
    View,
    none,
    stream,
)


@dataclass(frozen=True, slots=True)
class Counters:
    busy: int
    total: int
    free: int
    ram: int


def linux_counters(proc: Path) -> Counters:
    with (proc / "stat").open(encoding="ascii") as source:
        # Guest ticks are already counted in user and nice.
        ticks = [int(v) for v in source.readline().split()[1:9]]
    if len(ticks) < 5:
        raise ValueError("incomplete CPU counters")
    total = sum(ticks)
    memory: dict[str, int] = {}
    for line in (proc / "meminfo").read_text(encoding="ascii").splitlines():
        key, _, value = line.partition(":")
        if key in ("MemFree", "MemTotal"):
            memory[key] = int(value.split()[0]) * 1024
    if not memory.get("MemTotal") or "MemFree" not in memory:
        raise ValueError("incomplete memory counters")
    return Counters(total - ticks[3] - ticks[4], total, memory["MemFree"], memory["MemTotal"])


def darwin_counters() -> Counters:
    """Read Mach HOST_CPU_LOAD_INFO and HOST_VM_INFO in 32-bit words."""
    lib = ctypes.CDLL(None)
    port = ctypes.c_uint32
    lib.mach_host_self.restype = port
    lib.host_statistics.argtypes = [port, ctypes.c_int, ctypes.POINTER(port), ctypes.POINTER(port)]
    lib.mach_port_deallocate.argtypes = [port, port]
    task = port.in_dll(lib, "mach_task_self_")
    host = lib.mach_host_self()

    def words(flavor: int, count: int) -> tuple[int, ...]:
        buffer = (port * count)()
        size = port(count)
        if lib.host_statistics(host, flavor, buffer, ctypes.byref(size)) or size.value != count:
            raise OSError("Mach statistics unavailable")
        return tuple(buffer)

    try:
        cpu = words(3, 4)
        free_pages = words(2, 15)[0]
    finally:
        lib.mach_port_deallocate(task, host)
    page = os.sysconf("SC_PAGE_SIZE")
    return Counters(sum(cpu) - cpu[2], sum(cpu), free_pages * page, os.sysconf("SC_PHYS_PAGES") * page)


@dataclass(frozen=True, slots=True)
class Sample:
    counters: Counters
    available: int
    capacity: int
    time: str


def read_sample(path: Path) -> Sample:
    counts = darwin_counters() if sys.platform == "darwin" else linux_counters(Path("/proc"))
    disk = shutil.disk_usage(path)
    if disk.total <= 0 or counts.ram <= 0:
        raise OSError("capacity unavailable")
    return Sample(counts, disk.free, disk.total, datetime.now().strftime("%H:%M:%S"))


@dataclass(frozen=True, slots=True)
class Failure:
    reason: str


async def samples(path: Path, seconds: float) -> AsyncIterator[Sample | Failure]:
    while True:
        try:
            sample = await asyncio.to_thread(read_sample, path)
        except (OSError, ValueError) as exc:
            yield Failure(str(exc))
        else:
            yield sample
        await asyncio.sleep(seconds)


class Action(Enum):
    PAUSE = auto()
    SPEED = auto()
    QUIT = auto()


type Msg = Action | Sample | Failure


@dataclass(frozen=True, slots=True)
class Model:
    path: Path
    seconds: float = 1.0
    paused: bool = False
    latest: Sample | None = None
    cpu: float | None = None
    count: int = 0
    error: str = ""
    history: tuple[float, ...] = ()


def subscriptions(m: Model) -> tuple[Subscription[Msg], ...]:
    if m.paused:
        return ()
    path, seconds = m.path, m.seconds
    return (stream("metrics", lambda: samples(path, seconds), revision=(path, seconds)),)


def update(m: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case Action.QUIT:
            return Done(m)
        case Action.PAUSE:
            return replace(m, paused=not m.paused), none()
        case Action.SPEED:
            return replace(m, seconds={1.0: 2.0, 2.0: 0.5, 0.5: 1.0}[m.seconds]), none()
        case Failure(reason):
            return replace(m, error=reason), none()
        case Sample():
            cpu = None
            if m.latest:
                before = m.latest.counters
                elapsed = msg.counters.total - before.total
                busy = msg.counters.busy - before.busy
                if 0 <= busy <= elapsed and elapsed > 0:
                    cpu = busy / elapsed
            history = m.history if cpu is None else (*m.history[-35:], cpu)
            return replace(m, latest=msg, cpu=cpu, count=m.count + 1, error="", history=history), none()
        case _:
            assert_never(msg)


def capacity(label: str, free: int, total: int) -> View[Never]:
    """Keep each measurement on one line even when the numbers gain digits."""
    gib = 1024**3
    detail = f"{label:<11}{free / gib:.2f} / {total / gib:.2f} GiB"
    compact = f"{label} {free / total:.1%}"
    return FlexibleText(lambda width: (Span(detail if width >= len(detail) else compact),), natural_width=len(detail))


def shortcuts(width: int) -> tuple[Span, ...]:
    if width >= 40:
        return (Span("Space: pause/resume   s: speed   q: quit"),)
    return (Span("Space run s:rate q:quit"),)


def view(m: Model) -> View[Msg]:
    status = "Paused" if m.paused else "Live"
    header = HStack(
        Badge(status, color=Palette.warning if m.paused else Palette.success),
        Text(f"{m.seconds:g}s  /  Sample {m.count}"),
        Spacer(),
        Sparkline(m.history, color=Palette.primary).frame(max_width=36),
        gap=1,
    ).frame(height=1)
    sample = m.latest
    if sample is None:
        body = Text("Waiting for data" if not m.paused else "Press Space to resume").foreground(Palette.muted)
    else:
        c = sample.counters
        body = VStack(
            Text(
                "CPU busy   ",
                Span("sampling" if m.cpu is None else f"{m.cpu:.1%}", Style(foreground=Palette.primary, bold=True)),
            ),
            ProgressBar(m.cpu or 0),
            capacity("RAM free", c.free, c.ram),
            ProgressBar(min(1, c.free / c.ram), color=Palette.secondary),
            capacity("Disk free", sample.available, sample.capacity),
            ProgressBar(min(1, sample.available / sample.capacity), color=Palette.success),
            Text(f"{sample.time}  {m.path}").dim().frame(height=1),
        )
    return (
        VStack(
            header,
            Panel(body.expand(), title="System monitor"),
            Text(m.error).foreground(Palette.error).frame(height=1),
            FlexibleText(shortcuts, natural_width=40).foreground(Palette.primary),
        )
        .bind(" ", Action.PAUSE)
        .bind("s", Action.SPEED)
        .bind("q", Action.QUIT)
        .bind(KeyCode.ESCAPE, Action.QUIT)
    )


def application(path: Path) -> App[Model, Msg]:
    return App(initial=Model(path), update=update, view=view, subscriptions=subscriptions)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    try:
        application(Path(args.path).resolve()).run(FullScreen() if args.full else Inline(keep=False))
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError, EOFError) as exc:
        print(f"monitor: {str(exc)!r}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
