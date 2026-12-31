"""Replay buffered input through the live driver and a UTF-8 memory sink."""

import asyncio
import inspect
from collections.abc import AsyncIterator, Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns as clock

from examples.review.src.review.git import Hunk, Snapshot
from examples.review.src.review.main import application
from examples.review.src.review.model import Marks
from tubame import (
    App,
    ColorDepth,
    Done,
    Frame,
    FullScreen,
    Key,
    Mouse,
    MouseButton,
    Size,
    State,
    Step,
    Text,
    Theme,
    none,
    stream,
)
from tubame._app import Renderer
from tubame._events import End, Resize
from tubame._input import Input, Paste
from tubame._runtime import drive
from tubame._terminal.screen import Alternate

from .cases import Config
from .panes import application as pane_app

type Event = Input | Resize


@dataclass(frozen=True)
class Trace:
    events: int
    frames_ns: tuple[int, ...]
    output_bytes: int
    final: Frame

    @property
    def drain_ns(self) -> int:
        return sum(self.frames_ns)


class _Finished(Exception):
    """End a trace without the extra final snapshot of Done."""


def replay[S, M](app: App[S, M], size: Size, events: tuple[Event, ...], *, deliveries: int = 0) -> Trace:
    renderer = Renderer()
    screen = Alternate()
    previous: Frame | None = None
    elapsed: list[int] = []
    written = 0
    start = 0
    initial = size
    extent = size

    @contextmanager
    def listen(put: Callable[[Input | Resize | End], None]) -> Generator[None]:
        if not deliveries:
            for event in events:
                put(event)
            put(End(_Finished()))
        yield

    def resize(_: Resize) -> None:
        nonlocal extent, previous
        extent = Size(initial.width - 8, initial.height - 2) if extent == initial else initial
        previous = None

    def draw(state: State[S, M]) -> None:
        nonlocal previous, start, written
        _, frame = renderer.render(state, FullScreen(mouse=True), extent.width, extent.height)
        prefix = screen.reset(extent.height, extent.height) if previous is None and start else ""
        data = (prefix + screen.render(previous, frame, ColorDepth.TRUECOLOR)).encode()
        previous = frame
        now = clock()
        if start:
            elapsed.append(now - start)
            written += len(data)
        start = now

    def pointer(state: State[S, M], event: Mouse, count: int) -> Step[S, M]:
        return renderer.pointer(app, state, event, extent, count)

    try:
        # Run the same harness against a base checkout predating keyboard reuse.
        if "renderer" in inspect.signature(drive).parameters:
            asyncio.run(drive(app, app.start(), draw, listen, pointer, resize, lambda: extent, renderer=renderer))
        else:
            asyncio.run(drive(app, app.start(), draw, listen, pointer, resize, lambda: extent))
    except _Finished as end:
        # The driver unwraps a TaskGroup exception. Break its traceback
        # cycle before the next sample so it cannot pin the whole frame.
        end.__traceback__ = None
        end.__context__ = None
    if previous is None or not elapsed or not written:
        raise ValueError("trace produced no visible update")
    return Trace(deliveries or len(events), tuple(elapsed), written, previous)


def review(files: int) -> Snapshot:
    # Share immutable text. File and hunk identities are distinct.
    patch = tuple(f"+record {i:05}  return value_{i}" + (" 日本語" * 32 if i % 17 == 16 else "") for i in range(512))
    short = patch[:20]
    return Snapshot(
        "main",
        tuple(
            Hunk(str(i), "Working", f"src/変更/module{i // 5:06}.py", "change", patch if i % 5 == 0 else short, new=1)
            for i in range(files * 5)
        ),
    )


def scenarios(width: int) -> dict[str, tuple[Event, ...]]:
    down = Mouse(width - 8, 7, MouseButton.WHEEL_DOWN)
    up = Mouse(width - 8, 7, MouseButton.WHEEL_UP)
    files = Mouse(4, 7, MouseButton.WHEEL_DOWN)
    click = Mouse(4, 8)
    return {
        "wheel": (down,),
        "burst": (down,) * 30,
        "reverse": (down,) * 20 + (up,) * 10,
        "keyboard": (Key("j"),) * 8,
        "typing": tuple(map(Key, "/module0")),
        "paste": (Key("/"), Paste("module" * 128)),
        "modal": (Key("?"), Key("\x1b")),
        "resize": (Resize(),) * 4,
        "workflow": (down,) * 30
        + (up,) * 10
        + (Key("n"), Key("/"), Paste("module000002"), Key("\r"), Resize(), Resize(), Key("?"), Key("\x1b")),
        **({"select": (click,), "files": (files,), "click": (files,) * 6 + (click,)} if width >= 88 else {}),
    }


def prepare_traces(config: Config) -> dict[str, Callable[[], Trace]]:
    if config.width < 64 or config.height < 16 or config.items < config.height + 24:
        raise ValueError("replay requires width >= 64, height >= 16 and items >= height + 24")
    app = application(Path("."), review(config.items), Marks(), Theme())

    async def source() -> AsyncIterator[int]:
        for n in range(1, 31):
            yield n

    progress = App[int, int](
        initial=0,
        view=lambda n: Text(f"Progress: {n}"),
        update=lambda _, n: Done(n) if n == 30 else (n, none()),
        subscriptions=lambda _: (stream("progress", source),),
    )

    def bind(events: tuple[Event, ...]) -> Callable[[], Trace]:
        return lambda: replay(app, config.size, events)

    large = pane_app(config.items)
    small = pane_app(8)
    down = Mouse(config.width - 8, 7, MouseButton.WHEEL_DOWN)
    return {
        "panes-key": lambda: replay(large, config.size, (Key("j"),)),
        "panes-wheel": lambda: replay(large, config.size, (down,)),
        "panes-small": lambda: replay(small, config.size, (Key("j"),)),
        **{name: bind(events) for name, events in scenarios(config.width).items()},
        "stream": lambda: replay(progress, config.size, (), deliveries=30),
    }
