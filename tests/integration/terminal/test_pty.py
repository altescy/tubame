"""Exercise the POSIX resource boundary on private terminal pairs."""

import asyncio
import os
import select
import signal
import sys
import termios
import threading
from collections.abc import AsyncIterator, Generator
from contextlib import contextmanager

import pytest

from tubame.builtin.widgets import Button
from tubame.core import App, Done, FullScreen, Inline, Input, Key, KeyCode, Paste, Text, none, stream
from tubame.core._events import End, Resize
from tubame.core._terminal import session as _terminal


@contextmanager
def terminal() -> Generator[tuple[int, int]]:
    master, slave = os.openpty()
    stop, shutdown = os.pipe()

    def consume() -> None:
        # Darwin's TCSAFLUSH waits for the emulator to consume pending output.
        while True:
            ready, _, _ = select.select([master, stop], [], [])
            if stop in ready or not os.read(master, 4096):
                return

    emulator = threading.Thread(target=consume)
    emulator.start()
    try:
        termios.tcsetwinsize(slave, (10, 40))
        yield master, slave
    finally:
        os.close(shutdown)
        emulator.join()
        os.close(stop)
        os.close(slave)
        os.close(master)


def test_incremental_reader() -> None:
    async def exercise(master: int, slave: int) -> None:
        queue: asyncio.Queue[Input | End] = asyncio.Queue()
        loop = asyncio.get_running_loop()
        with _terminal.screen(slave, slave, 3, full=False, keep=True), _terminal.listen(slave, queue.put_nowait):
            for chunk in (b"\xe3", b"\x81", b"\x82\x1b[", b"A\x1bOPz\x1b"):
                os.write(master, chunk)
            async with asyncio.timeout(2):
                assert await queue.get() == Key("あ")
                assert await queue.get() == Key(KeyCode.UP)
                assert await queue.get() == Key("z")
        assert not loop.remove_reader(slave)

    with terminal() as (master, slave):
        saved = termios.tcgetattr(slave)
        asyncio.run(exercise(master, slave))
        assert termios.tcgetattr(slave) == saved


def test_control_keys_and_paste_reach_decoder_verbatim() -> None:
    async def exercise(master: int, slave: int) -> None:
        queue: asyncio.Queue[Input | End] = asyncio.Queue()
        with _terminal.screen(slave, slave, 3, full=True, keep=False), _terminal.listen(slave, queue.put_nowait):
            os.write(master, b"\x13\x11\x1b[200~a\r\nb\x1b[201~")
            async with asyncio.timeout(2):
                assert await queue.get() == Key("s", ctrl=True)
                assert await queue.get() == Key("q", ctrl=True)
                assert await queue.get() == Paste("a\r\nb")

    with terminal() as (master, slave):
        saved = termios.tcgetattr(slave)
        saved[0] |= termios.IXON | termios.ICRNL
        termios.tcsetattr(slave, termios.TCSANOW, saved)
        asyncio.run(exercise(master, slave))
        assert termios.tcgetattr(slave) == saved


def test_failed_output_restores_attributes(monkeypatch: pytest.MonkeyPatch) -> None:
    with terminal() as (_, slave):
        saved = termios.tcgetattr(slave)

        def fail(fd: int, data: object) -> int:
            raise OSError("write failed")

        with monkeypatch.context() as patch:
            patch.setattr(os, "write", fail)
            with pytest.raises(OSError, match="write failed"), _terminal.screen(slave, slave, 3, full=True, keep=False):
                pytest.fail("screen entry should have failed")
        assert termios.tcgetattr(slave) == saved


@pytest.mark.parametrize("mode", [FullScreen(), Inline(keep=False)])
def test_session_cancellation(mode: FullScreen | Inline, monkeypatch: pytest.MonkeyPatch) -> None:
    async def exercise(slave: int) -> None:
        ready = asyncio.Event()

        def view(_: int):
            ready.set()
            return Button("accept", "Accept", on_press="accept")

        app = App[int, str](initial=0, view=view, update=lambda m, _: Done(m))
        async with asyncio.timeout(2):
            child = asyncio.create_task(app.run_async(mode))
            await ready.wait()
            with pytest.raises(RuntimeError, match="already in use"):
                await app.run_async(mode)
            child.cancel()
            with pytest.raises(asyncio.CancelledError):
                await child
        assert not asyncio.get_running_loop().remove_reader(slave)

    with terminal() as (_, slave):
        saved = termios.tcgetattr(slave)
        with (
            os.fdopen(slave, "r", closefd=False) as reader,
            os.fdopen(slave, "w", closefd=False) as writer,
            monkeypatch.context() as patch,
        ):
            patch.setattr(sys, "stdin", reader)
            patch.setattr(sys, "stdout", writer)
            asyncio.run(exercise(slave))
        assert termios.tcgetattr(slave) == saved


def test_non_tty(monkeypatch: pytest.MonkeyPatch) -> None:
    with open(os.devnull, encoding="utf-8") as f:
        monkeypatch.setattr(sys, "stdin", f)
        with pytest.raises(RuntimeError, match="interactive"):
            _terminal.streams()


@pytest.mark.parametrize("host_owns_signal", [False, True])
def test_resize_monitor_lifetime(host_owns_signal: bool) -> None:
    original = signal.getsignal(signal.SIGWINCH)

    def host(signum: int, frame: object) -> None:
        pass

    async def exercise(slave: int) -> None:
        queue: asyncio.Queue[Input | End | Resize] = asyncio.Queue()
        with _terminal.monitor(slave, slave, os.get_terminal_size(slave), queue.put_nowait):
            if host_owns_signal:
                assert signal.getsignal(signal.SIGWINCH) is host
            else:
                # A rapid out-and-back invalidates the display even at the same size.
                signal.raise_signal(signal.SIGWINCH)
                signal.raise_signal(signal.SIGWINCH)
                assert await asyncio.wait_for(queue.get(), 2) == Resize()
                assert queue.empty()
            termios.tcsetwinsize(slave, (12, 34))
            assert await asyncio.wait_for(queue.get(), 2) == Resize()
        assert signal.getsignal(signal.SIGWINCH) == (host if host_owns_signal else signal.SIG_DFL)

    assert original is not None
    try:
        signal.signal(signal.SIGWINCH, host if host_owns_signal else signal.SIG_DFL)
        with terminal() as (_, slave):
            asyncio.run(exercise(slave))
    finally:
        signal.signal(signal.SIGWINCH, original)


def test_inline_resize_burst_settles_once() -> None:
    async def exercise(slave: int) -> None:
        queue: asyncio.Queue[Input | End | Resize] = asyncio.Queue()
        with _terminal.monitor(slave, slave, os.get_terminal_size(slave), queue.put_nowait, inline=True):
            async with asyncio.timeout(3):
                for size in ((19, 88), (8, 21), (10, 40)):
                    termios.tcsetwinsize(slave, size)
                    assert await queue.get() == Resize(settled=False)
                assert await queue.get() == Resize(settled=True)
                assert queue.empty()

    with terminal() as (_, slave):
        asyncio.run(exercise(slave))


@pytest.mark.parametrize("mode", [FullScreen(mouse=True), Inline(keep=False)])
def test_failed_source_restores_session(mode: FullScreen | Inline, monkeypatch: pytest.MonkeyPatch) -> None:
    async def exercise(slave: int) -> None:
        async def failure() -> AsyncIterator[str]:
            yield "ready"
            raise OSError("feed disconnected")

        app = App[int, str](
            initial=0,
            view=lambda _: Text("source"),
            update=lambda n, _: (n + 1, none()),
            subscriptions=lambda _: (stream("feed", failure),),
        )
        async with asyncio.timeout(2):
            for _ in range(2):
                with pytest.raises(OSError, match="feed disconnected"):
                    await app.run_async(mode)
                assert not asyncio.get_running_loop().remove_reader(slave)

    with terminal() as (_, slave):
        saved = termios.tcgetattr(slave)
        with (
            os.fdopen(slave, "r", closefd=False) as reader,
            os.fdopen(slave, "w", closefd=False) as writer,
            monkeypatch.context() as patch,
        ):
            patch.setattr(sys, "stdin", reader)
            patch.setattr(sys, "stdout", writer)
            asyncio.run(exercise(slave))
        assert termios.tcgetattr(slave) == saved


def test_terminal_reserved_before_attribute_capture(monkeypatch: pytest.MonkeyPatch) -> None:
    from concurrent.futures import ThreadPoolExecutor

    with terminal() as (_, fd):
        saved = termios.tcgetattr(fd)
        get = termios.tcgetattr
        entered = threading.Event()
        resume = threading.Event()

        def pause(reader: int) -> list[object]:
            if not entered.is_set():
                entered.set()
                assert resume.wait(3)
            return get(reader)

        def acquire() -> None:
            with _terminal.screen(fd, fd, 10, full=True, keep=False):
                pass

        monkeypatch.setattr(termios, "tcgetattr", pause)
        with ThreadPoolExecutor(1) as pool:
            first = pool.submit(acquire)
            try:
                assert entered.wait(3)
                with pytest.raises(RuntimeError, match="already in use"):
                    acquire()
            finally:
                resume.set()
                first.result()
        assert get(fd) == saved
        acquire()


def test_failed_capture_releases_terminal_and_other_terminals_are_independent(monkeypatch: pytest.MonkeyPatch) -> None:
    with terminal() as (_, a), terminal() as (_, b):

        def fail(reader: int) -> None:
            raise OSError("capture failed")

        with monkeypatch.context() as patch:
            patch.setattr(termios, "tcgetattr", fail)
            with pytest.raises(OSError, match="capture failed"), _terminal.screen(a, a, 10, full=True, keep=False):
                pytest.fail("failed capture entered the screen")
        with _terminal.screen(a, a, 10, full=True, keep=False), _terminal.screen(b, b, 10, full=True, keep=False):
            pass


pytestmark = pytest.mark.terminal
