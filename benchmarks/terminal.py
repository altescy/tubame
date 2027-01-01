"""End-to-end interaction probes in a private PTY or isolated tmux server."""

import os
import select
import shlex
import subprocess
import sys
import termios
import time
from collections.abc import Callable, Generator
from contextlib import ExitStack, contextmanager
from time import perf_counter_ns as clock

from tubame.core import App, Done, FullScreen, Key, LazyVStack, ScrollView, Text

from . import panes

BURST = "\x1b[<65;4;7M" * 30
END = b"\r\x1b[H"


def client() -> None:
    def label(i: int) -> str:
        if i == 39:
            return "READY"
        if i == 129:
            return "FINISHED"
        return str(i % 10) * 40

    rows = LazyVStack(1_000_000, content=lambda i: Text(label(i)).expand())
    app = App[int, int](
        initial=0,
        view=lambda _: ScrollView(rows, height=40).bind(Key("q"), 1, priority=True),
        update=lambda _, n: Done(n),
    )
    app.run(FullScreen(mouse=True))


@contextmanager
def _pty(ready: bytes, *args: str) -> Generator[Callable[[bytes, bytes], dict[str, int]]]:
    with ExitStack() as stack:
        master, slave = os.openpty()
        stack.callback(os.close, master)
        stack.callback(os.close, slave)
        termios.tcsetwinsize(slave, (40, 120))
        child = subprocess.Popen([sys.executable, "-m", "benchmarks.terminal", *args], stdin=slave, stdout=slave)
        stack.enter_context(child)
        stack.callback(child.kill)

        def read_until(marker: bytes, end: bytes = END) -> tuple[int, bytes]:
            deadline = time.monotonic() + 10
            data = bytearray()
            first = 0
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([master], [], [], remaining)[0]:
                    raise TimeoutError("missing PTY frame")
                chunk = os.read(master, 65536)
                if not chunk:
                    raise EOFError("PTY closed")
                first = first or clock()
                data.extend(chunk)
                if marker in data and data.endswith(end):
                    return first, bytes(data)

        def exchange(payload: bytes, marker: bytes) -> dict[str, int]:
            start = clock()
            if os.write(master, payload) != len(payload):
                raise OSError("partial PTY input")
            first, data = read_until(marker)
            stop = clock()
            return {
                "first_byte_ns": first - start,
                "complete_ns": stop - start,
                "output_bytes": len(data),
                "frames": data.count(END),
            }

        read_until(ready)
        yield exchange
        os.write(master, b"q")
        # Drain the last snapshot before waiting for the child.
        read_until(b"\x1b[?1049l", b"\x1b[?25h")
        if child.wait(timeout=5):
            raise RuntimeError("terminal client failed")


def pty_probe() -> dict[str, int]:
    with _pty(b"READY") as exchange:
        return exchange(BURST.encode(), b"FINISHED")


def cadence_probe(samples: int) -> dict[str, list[dict[str, int]]]:
    """One input in flight, rotating the order of all four conditions."""
    cases = (
        ("key-next", b"j", 1, 0),
        ("key-idle", b"j", 1, 40),
        ("wheel-next", b"\x1b[<65;90;8M", 3, 0),
        ("wheel-idle", b"\x1b[<65;90;8M", 3, 40),
    )
    timings: dict[str, list[dict[str, int]]] = {name: [] for name, *_ in cases}
    offset = 0
    with _pty(panes.marker(0).encode(), "cadence") as exchange:
        for i in range(samples + 1):
            shift = i % len(cases)
            for name, payload, step, delay in cases[shift:] + cases[:shift]:
                if delay:
                    time.sleep(delay / 1000)
                offset += step
                row = exchange(payload, panes.marker(offset).encode())
                if i:
                    timings[name].append(row)
    return timings


def tmux_probe() -> dict[str, int]:
    server = ["tmux", "-L", f"tubame-bench-{os.getpid()}-{clock()}", "-f", os.devnull]

    def run(*args: str) -> bytes:
        return subprocess.check_output([*server, *args], timeout=5)

    def see(marker: bytes) -> None:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if marker in run("capture-pane", "-p"):
                return
        raise TimeoutError("missing tmux frame")

    try:
        run("new-session", "-d", "-x", "120", "-y", "40", shlex.join([sys.executable, "-m", "benchmarks.terminal"]))
        see(b"READY")
        start = clock()
        run("send-keys", "-l", BURST)
        see(b"FINISHED")
        return {"complete_ns": clock() - start}
    finally:
        subprocess.run([*server, "kill-server"], check=False, timeout=5, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    if sys.argv[1:] == ["cadence"]:
        panes.application(1000).run(FullScreen(mouse=True))
    else:
        client()
