"""Use an isolated emulator to check screen history, input and restoration."""

import os
import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Generator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
requires_tmux = pytest.mark.skipif(shutil.which("tmux") is None, reason="requires tmux")


class Emulator:
    def __init__(self) -> None:
        self.socket = f"tubame-{os.getpid()}-{time.monotonic_ns()}"

    def tmux(self, *args: str) -> str:
        return subprocess.check_output(["tmux", "-L", self.socket, "-f", os.devnull, *args], text=True, timeout=5)

    def launch(self, script: str, *args: str, output: Path | None = None, height: int = 6) -> None:
        target = ["-m", script] if script.startswith("examples.") else [str(ROOT / script)]
        command = shlex.join([sys.executable, *target, *args])
        if output is not None:
            command += " > " + shlex.quote(str(output))
        # Keep the harness alive when the child receives Ctrl+C.
        cmd = (
            "trap ':' INT; old=$(stty -g); printf '1\\n2\\n3\\n4\\nBEFORE\\n'; "
            + command
            + '; code=$?; [ "$old" = "$(stty -g)" ] && echo RESTORED; echo "PROMPT:$code"; read line'
        )
        self.tmux("new-session", "-c", str(ROOT), "-d", "-x", "46", "-y", str(height), cmd)

    def see(self, text: str, *, history: bool = False) -> str:
        deadline = time.monotonic() + 5
        while True:
            screen = self.tmux("capture-pane", "-p", *(["-S", "-"] if history else []))
            if text in screen:
                return screen
            if time.monotonic() > deadline:
                pytest.fail(f"Missing {text!r}:\\n{screen}")
            time.sleep(0.02)

    def send(self, *keys: str) -> None:
        self.tmux("send-keys", *keys)


@pytest.fixture
def term(monkeypatch: pytest.MonkeyPatch) -> Generator[Emulator]:
    monkeypatch.delenv("NO_COLOR", raising=False)
    terminal = Emulator()
    try:
        yield terminal
    finally:
        subprocess.run(["tmux", "-L", terminal.socket, "kill-server"], check=False, timeout=5)
