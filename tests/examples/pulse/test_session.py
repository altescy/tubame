from pathlib import Path

import pytest

from tests.support.tmux import Emulator, requires_tmux


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_pulse(term: Emulator, tmp_path: Path) -> None:
    log = tmp_path / "events.log"
    log.write_text("WARN train delayed\n")
    term.launch("examples.pulse", str(tmp_path), "--log", str(log), height=27)
    term.see("System monitor")
    term.send("s")
    term.see("Every 2s")
    term.send("Space")
    term.see("Paused")
    term.send("2")
    term.see("events.log")
    term.send("3")
    term.see("train delayed")
    term.send("f")
    term.see("Warnings and errors")
    term.send("1")
    term.see("Paused")
    term.send("q")
    term.see("PROMPT:0")
