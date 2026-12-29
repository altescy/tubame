from pathlib import Path

import pytest

from tests.support.tmux import Emulator, requires_tmux

pytestmark = [requires_tmux, pytest.mark.terminal, pytest.mark.tmux]


@pytest.mark.parametrize("mode", ["--full", "--light", "--mono"])
def test_dashboard(term: Emulator, tmp_path: Path, mode: str) -> None:
    root = tmp_path / "data"
    root.mkdir()
    term.launch("examples/pulse/dashboard.py", mode, str(root), height=26)
    term.see("No regular files")
    (root / "added.txt").write_text("refresh")
    term.send("Enter")
    term.see("added.txt")
    term.send("Tab", "Enter")
    screen = term.see("PROMPT:0", history=True)
    assert "RESTORED" in screen
    assert ("added.txt" in screen) == (mode != "--full")


@pytest.mark.parametrize("full", [True, False])
def test_resize_without_input(term: Emulator, tmp_path: Path, full: bool) -> None:
    term.launch("examples/pulse/dashboard.py", *(["--full"] if full else []), str(tmp_path), height=25)
    term.see("No regular files")
    term.tmux("resize-window", "-x", "96", "-y", "21")
    term.see("File system " + "─" * 31)
    wide = term.tmux("capture-pane", "-p")
    assert any("File system" in line and "Largest files here" in line for line in wide.splitlines())
    term.send("Tab")
    term.see("› Close")
    term.tmux("resize-window", "-x", "42", "-y", "18")
    term.see("File system " + "─" * (26 if full else 25) + "╮")
    narrow = term.tmux("capture-pane", "-p")
    assert "› Close" in narrow
    assert all("Largest files here" not in line for line in narrow.splitlines() if "File system" in line)
    term.send("Enter")
    result = term.see("PROMPT:0", history=True)
    assert "RESTORED" in result and "BEFORE" in result


@pytest.mark.parametrize("full", [False, True])
def test_monitor_timer(term: Emulator, full: bool) -> None:
    term.launch("examples/pulse/monitor.py", *(["--full"] if full else []), height=22)
    screen = term.see("Sample 2")
    assert "Disk free" in screen and "╰" in screen and "q: quit" in screen
    term.send("Space")
    term.see("Paused")
    term.send("s")
    term.see("2s  /  Sample")
    term.send("Space")
    term.see("Live")
    assert "q: quit" in term.see("Sample 3")
    term.send("q")
    assert "RESTORED" in term.see("PROMPT:0", history=True)


@pytest.mark.parametrize("full", [False, True])
def test_log_watch(term: Emulator, tmp_path: Path, full: bool) -> None:
    path = tmp_path / "watch.log"
    path.write_text("INFO starting\nWARN slow\n", encoding="utf-8")
    term.launch("examples/pulse/log_watch.py", str(path), *(["--full"] if full else []), height=22)
    term.see("INFO starting")
    term.send("Space")
    term.see("Paused")
    with path.open("a", encoding="utf-8") as writer:
        writer.write("ERROR timeout\n")
    term.send("f")
    screen = term.see("Warnings and errors")
    assert "INFO starting" not in screen and "ERROR timeout" not in screen
    term.send("Space")
    term.see("ERROR timeout")
    term.send("?")
    term.see("Only complete lines")
    term.send("?")
    term.see("ERROR timeout")
    term.send("q")
    assert "RESTORED" in term.see("PROMPT:0", history=True)
