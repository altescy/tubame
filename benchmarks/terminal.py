"""End-to-end wheel burst probes in a private PTY or isolated tmux server."""

import os
import select
import shlex
import subprocess
import sys
import termios
import time
from contextlib import ExitStack
from time import perf_counter_ns as clock

from tubame import App, Done, FullScreen, Key, LazyVStack, ScrollView, Text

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


def pty_probe() -> dict[str, int]:
    with ExitStack() as stack:
        master, slave = os.openpty()
        stack.callback(os.close, master)
        stack.callback(os.close, slave)
        termios.tcsetwinsize(slave, (40, 120))
        child = subprocess.Popen([sys.executable, "-m", "benchmarks.terminal"], stdin=slave, stdout=slave)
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

        read_until(b"READY")
        start = clock()
        if os.write(master, BURST.encode()) != len(BURST):
            raise OSError("partial PTY input")
        first, data = read_until(b"FINISHED")
        stop = clock()
        os.write(master, b"q")
        # Drain the last snapshot before waiting for the child.
        read_until(b"\x1b[?1049l", b"\x1b[?25h")
        if child.wait(timeout=5):
            raise RuntimeError("terminal client failed")
        return {
            "first_byte_ns": first - start,
            "complete_ns": stop - start,
            "output_bytes": len(data),
            "frames": data.count(END),
        }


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
    client()
