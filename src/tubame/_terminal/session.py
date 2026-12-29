"""POSIX resource lifetime and xterm-compatible output. No application logic."""

import asyncio
import os
import signal
import sys
import termios
import threading
import tty
from collections.abc import Callable, Generator
from contextlib import contextmanager

from .._events import End, Resize
from .._input import Input
from ..style import ColorDepth
from .ansi import detect
from .input import Decoder
from .screen import Screen

_ESCAPE_SECONDS = 0.05
# Leave the primary screen clear during a drag, including terminal multiplexer resize batches.
_INLINE_QUIET_SECONDS = 0.3
_owners: set[str] = set()
_owner_lock = threading.Lock()


@contextmanager
def _reserve(name: str) -> Generator[None]:
    with _owner_lock:
        if name in _owners:
            raise RuntimeError("terminal is already in use")
        _owners.add(name)
    try:
        yield
    finally:
        with _owner_lock:
            _owners.remove(name)


def write_all(fd: int, text: str) -> None:
    remaining = memoryview(text.encode("utf-8"))
    while remaining:
        count = os.write(fd, remaining)
        if not count:
            raise OSError("terminal write made no progress")
        remaining = remaining[count:]


def streams() -> tuple[int, int, os.terminal_size]:
    """Validate before touching the terminal, including redirected streams."""
    try:
        reader, writer = sys.stdin.fileno(), sys.stdout.fileno()
        if not os.isatty(reader) or not os.isatty(writer) or os.ttyname(reader) != os.ttyname(writer):
            raise RuntimeError("input and output must share an interactive terminal")
        return reader, writer, os.get_terminal_size(writer)
    except (OSError, ValueError, AttributeError) as exc:
        raise RuntimeError("interactive terminal required") from exc


def resolve_color_depth(requested: ColorDepth | None) -> ColorDepth:
    """Resolve the terminal palette once before measuring the initial view."""
    return detect(os.environ, requested)


@contextmanager
def screen(
    reader: int,
    writer: int,
    height: int,
    *,
    full: bool,
    keep: bool,
    color_depth: ColorDepth | None = None,
    mouse: bool = False,
) -> Generator[Screen]:
    with _reserve(os.ttyname(reader)):
        surface = Screen(
            lambda text: write_all(writer, text),
            height,
            full=full,
            keep=keep,
            mouse=mouse,
            depth=color_depth if color_depth is not None else resolve_color_depth(None),
        )
        saved = termios.tcgetattr(reader)
        sys.stdout.flush()
        try:
            mode = saved.copy()
            tty.cfmakecbreak(mode)
            # Deliver Ctrl+S/Q and preserve CRLF for the paste normalizer.
            mode[0] &= ~(termios.IXON | termios.ICRNL)
            termios.tcsetattr(reader, termios.TCSANOW, mode)
            try:
                surface.enter()
                yield surface
            finally:
                surface.leave()
        finally:
            termios.tcsetattr(reader, termios.TCSAFLUSH, saved)


@contextmanager
def listen(fd: int, put: Callable[[Input | End], None]) -> Generator[None]:
    loop = asyncio.get_running_loop()
    decoder = Decoder()
    timer: asyncio.TimerHandle | None = None

    def expire() -> None:
        if (event := decoder.expire()) is not None:
            put(event)

    def read() -> None:
        nonlocal timer
        if timer is not None:
            timer.cancel()
            timer = None
        try:
            data = os.read(fd, 4096)
            if not data:
                raise EOFError()
        except (EOFError, OSError) as exc:
            loop.remove_reader(fd)
            put(End(exc))
            return
        for event in decoder.feed(data):
            put(event)
        if decoder.waiting:
            timer = loop.call_later(_ESCAPE_SECONDS, expire)

    loop.add_reader(fd, read)
    try:
        yield
    finally:
        loop.remove_reader(fd)
        if timer is not None:
            timer.cancel()


@contextmanager
def monitor(
    reader: int,
    writer: int,
    initial: os.terminal_size,
    put: Callable[[Input | End | Resize], None],
    *,
    inline: bool = False,
) -> Generator[None]:
    """Invalidate even when a resize burst returns to its starting dimensions.

    An embedded loop may already own SIGWINCH. Keep polling for such hosts,
    worker threads and terminal pairs without a controlling process group.
    """
    loop = asyncio.get_running_loop()
    last = initial
    timer: asyncio.TimerHandle
    settled: asyncio.TimerHandle | None = None
    active = True
    pending = False

    def check(force: bool = False) -> None:
        nonlocal last, pending, settled
        if not active:
            return
        if force:
            pending = False
        try:
            size = dimensions(writer)
        except OSError as exc:
            put(End(exc))
            return
        if force or size != last:
            last = size
            if not inline:
                put(Resize())
            else:
                if settled is not None:
                    settled.cancel()
                put(Resize(settled=False))
                settled = loop.call_later(_INLINE_QUIET_SECONDS, put, Resize())

    def tick() -> None:
        nonlocal timer
        check()
        timer = loop.call_later(0.1, tick)

    def invalidate(signum: int, frame: object) -> None:
        nonlocal pending
        if active and not pending:
            pending = True
            loop.call_soon_threadsafe(check, True)

    with listen(reader, put):
        own = (
            threading.current_thread() is threading.main_thread()
            and signal.getsignal(signal.SIGWINCH) == signal.SIG_DFL
        )
        if own:
            signal.signal(signal.SIGWINCH, invalidate)
        try:
            check()
            timer = loop.call_later(0.1, tick)
            try:
                yield
            finally:
                active = False
                if settled is not None:
                    settled.cancel()
                timer.cancel()
        finally:
            if own and signal.getsignal(signal.SIGWINCH) is invalidate:
                signal.signal(signal.SIGWINCH, signal.SIG_DFL)


def dimensions(writer: int) -> os.terminal_size:
    return os.get_terminal_size(writer)
