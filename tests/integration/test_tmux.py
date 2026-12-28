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

from tubame import FullScreen, Inline

from .resize_app import app as resize_app

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(shutil.which("tmux") is None, reason="requires tmux")


class Emulator:
    def __init__(self) -> None:
        self.socket = f"tubame-{os.getpid()}-{time.monotonic_ns()}"

    def tmux(self, *args: str) -> str:
        return subprocess.check_output(["tmux", "-L", self.socket, "-f", os.devnull, *args], text=True, timeout=5)

    def launch(self, script: str, *args: str, output: Path | None = None, height: int = 6) -> None:
        command = shlex.join([sys.executable, str(ROOT / script), *args])
        if output is not None:
            command += " > " + shlex.quote(str(output))
        # Keep the harness alive when the child receives Ctrl+C.
        cmd = (
            "trap ':' INT; old=$(stty -g); printf '1\\n2\\n3\\n4\\nBEFORE\\n'; "
            + command
            + '; code=$?; [ "$old" = "$(stty -g)" ] && echo RESTORED; echo "PROMPT:$code"; read line'
        )
        self.tmux("new-session", "-d", "-x", "46", "-y", str(height), cmd)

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
def term() -> Generator[Emulator]:
    terminal = Emulator()
    try:
        yield terminal
    finally:
        subprocess.run(["tmux", "-L", terminal.socket, "kill-server"], check=False, timeout=5)


@pytest.mark.parametrize("mode", ["inline", "full"])
def test_async_picker(term: Emulator, mode: str) -> None:
    term.launch("tests/integration/picker_app.py", mode)
    term.see("Find:")
    term.send("!")
    term.see("offline")
    term.send("BSpace", "e", "l")
    term.see("[Elixir]")
    term.send("Tab", "Space", "Tab", "Tab")
    assert "Selected: Elm" in term.see("> [Accept]")
    term.send("Enter")
    assert "BEFORE\nPicked: Elm\nRESTORED\nPROMPT:0" in term.see("PROMPT:0", history=True)
    assert term.tmux("display-message", "-p", "#{cursor_flag}").strip() == "1"


def test_retained_inline(term: Emulator) -> None:
    term.launch("tests/integration/picker_app.py", "keep")
    term.see("Find:")
    term.send("Tab", "Enter")
    screen = term.see("PROMPT:0", history=True)
    assert "BEFORE\n  Find:" in screen
    assert "> [Accept]\nPicked:\nRESTORED" in screen


def test_ctrl_c(term: Emulator, tmp_path: Path) -> None:
    (tmp_path / "item").touch()
    term.launch("examples/file_picker.py", "--full", str(tmp_path))
    term.see("Find:")
    term.send("C-c")
    assert "BEFORE\nRESTORED\nPROMPT:130" in term.see("PROMPT:130", history=True)


@pytest.mark.parametrize("mode", ["--full", "--light", "--mono"])
def test_dashboard(term: Emulator, tmp_path: Path, mode: str) -> None:
    root = tmp_path / "data"
    root.mkdir()
    term.launch("examples/dashboard.py", mode, str(root), height=26)
    term.see("No regular files")
    (root / "added.txt").write_text("refresh")
    term.send("Enter")
    term.see("added.txt")
    term.send("Tab", "Enter")
    screen = term.see("PROMPT:0", history=True)
    assert "RESTORED" in screen
    assert ("added.txt" in screen) == (mode != "--full")


def test_pipe_output(term: Emulator, tmp_path: Path) -> None:
    root = tmp_path / "files"
    root.mkdir()
    selected = root / "space here.txt"
    selected.touch()
    (root / "ignored.md").touch()
    output = tmp_path / "result"
    term.launch("examples/file_picker.py", "--print0", str(root), output=output)
    term.see("Find:")
    term.send("t", "x", "t")
    term.see("Files: 1")
    term.send("Tab", "Space", "Tab", "Tab", "Tab")
    term.see("> [Accept]")
    term.send("Enter")
    assert "BEFORE\nRESTORED\nPROMPT:0" in term.see("PROMPT:0", history=True)
    assert output.read_bytes() == os.fsencode(selected.resolve()) + b"\0"


@pytest.mark.parametrize("full", [True, False])
def test_resize_without_input(term: Emulator, tmp_path: Path, full: bool) -> None:
    term.launch("examples/dashboard.py", *(["--full"] if full else []), str(tmp_path), height=25)
    term.see("No regular files")
    term.tmux("resize-window", "-x", "96", "-y", "21")
    term.see("File system " + "─" * 31)
    wide = term.tmux("capture-pane", "-p")
    assert any("File system" in line and "Largest files here" in line for line in wide.splitlines())
    term.send("Tab")
    term.see("> [Close]")
    term.tmux("resize-window", "-x", "42", "-y", "18")
    term.see("File system " + "─" * (26 if full else 25) + "╮")
    narrow = term.tmux("capture-pane", "-p")
    assert "> [Close]" in narrow
    assert all("Largest files here" not in line for line in narrow.splitlines() if "File system" in line)
    term.send("Enter")
    result = term.see("PROMPT:0", history=True)
    assert "RESTORED" in result and "BEFORE" in result


def test_resize_inline_cleanup(term: Emulator) -> None:
    term.launch("tests/integration/picker_app.py", "inline", height=10)
    term.see("Find:")
    term.tmux("resize-window", "-x", "30", "-y", "7")
    term.send("Tab", "Enter")
    result = term.see("PROMPT:0", history=True)
    assert "BEFORE" in result and "RESTORED" in result
    assert "Find:" not in result


def assert_viewport(term: Emulator, full: bool, width: int, height: int) -> None:
    """Compare all visible rows, excluding only the shell prefix before the anchor."""
    state = resize_app.start()
    size = state.size(FullScreen() if full else Inline(), width, height)
    expected = [row.rstrip() for row in state.lines(size)]
    deadline = time.monotonic() + 3
    while True:
        rows = term.tmux("capture-pane", "-p").splitlines()
        cursor = term.tmux("display-message", "-p", "#{cursor_x} #{cursor_y} #{alternate_on}").split()
        origin = int(cursor[1])
        prefix = rows[:origin]
        shell = ["1", "2", "3", "4", "BEFORE"]
        valid_prefix = not prefix if full else prefix == shell[len(shell) - origin :]
        if (
            cursor[0] == "0"
            and cursor[2] == str(int(full))
            and valid_prefix
            and len(rows) == height
            and rows[origin:] == expected + [""] * (height - origin - len(expected))
        ):
            return
        if time.monotonic() > deadline:
            pytest.fail(f"{width}x{height} cursor={cursor} expected={expected!r} visible={rows!r}")
        time.sleep(0.02)


@pytest.mark.parametrize("mode", ["full", "inline", "keep"])
def test_repeated_resize(term: Emulator, mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    full = mode == "full"
    term.launch("tests/integration/resize_app.py", mode, height=21)
    term.see("> [EXIT]")
    assert_viewport(term, full, 46, 21)
    for w, h in [(90, 22), (32, 18), (75, 24), (20, 8), (85, 24), (33, 19), (72, 23)] * 2:
        term.tmux("resize-window", "-x", str(w), "-y", str(h))
        assert_viewport(term, full, w, h)
    if full:
        last = term.tmux("capture-pane", "-p", "-e", "-N", "-S", "22", "-E", "22")
        assert "\x1b[44m" + " " * 72 in last
    term.send("Enter")
    term.see("PROMPT:0")
    visible = term.tmux("capture-pane", "-p")
    assert "RESTORED" in visible
    assert visible.count("[EXIT]") == int(mode == "keep")
    history = term.tmux("capture-pane", "-p", "-S", "-")
    assert history.count("BEFORE") == 1
    if full:
        assert "[EXIT]" not in history


@pytest.mark.parametrize("mode", ["full", "inline", "keep"])
def test_resize_bursts(term: Emulator, mode: str) -> None:
    term.launch("tests/integration/resize_app.py", mode, height=21)
    term.see("> [EXIT]")
    for _ in range(3):
        for w, h in [(88, 19), (40, 13), (21, 8), (107, 31), (39, 14), (68, 20)]:
            term.tmux("resize-window", "-x", str(w), "-y", str(h))
        assert_viewport(term, mode == "full", 68, 20)
    term.send("Enter")
    result = term.see("PROMPT:0")
    assert "RESTORED" in result
    assert result.count("[EXIT]") == int(mode == "keep")


@pytest.mark.parametrize("full", [False, True])
def test_outline_input(term: Emulator, tmp_path: Path, full: bool) -> None:
    source = tmp_path / "index.md"
    source.write_text("# Alpha\nFirst section\n## Beta\nSecond section\n", encoding="utf-8")
    term.launch("examples/outline.py", str(source), *(["--full"] if full else []), height=22)
    term.see("> Find: _")
    term.send("B", "t", "a", "Left", "Left", "e")
    term.see("Find: Be_ta")
    term.send("Enter")
    term.see("Preview at line 3")
    term.send("m")
    term.see("m: source")
    term.send("m")
    term.see("m: render")
    term.send("Down")
    term.see("Preview at line 4")
    term.send("Escape")
    term.see("> Find: Beta_")
    term.send("Home", "DC", "DC", "DC", "DC")
    term.see("> Find: _")
    term.send("BTab")
    term.see("> [   3  Beta]")
    if full:
        # Inject the SGR report a terminal would send for a primary press.
        term.tmux("send-keys", "-l", "\x1b[<0;6;4M")
        term.see("Preview at line 1")
        term.send("Escape")
        term.see("> [   1  Alpha]")
    term.send("Escape")
    result = term.see("PROMPT:0", history=True)
    assert "RESTORED" in result and "BEFORE" in result
    assert term.tmux("display-message", "-p", "#{mouse_standard_flag}").strip() in ("0", "")


@pytest.mark.parametrize("full", [False, True])
def test_csv_viewer(term: Emulator, tmp_path: Path, full: bool) -> None:
    data = tmp_path / "data.csv"
    data.write_text("City,Code\nTokyo,TYO\nOsaka,OSA\n", encoding="utf-8")
    term.launch("examples/csv_viewer.py", str(data), *(["--full"] if full else []), height=24)
    term.see("> Find: _")
    term.send("o", "Tab", "Right")
    term.see("> < Sort: Code >")
    term.send("Tab", "Space", "Tab")
    term.see("> Tokyo")
    term.send("Enter")
    term.see("Field 1/2: City")
    term.send("Down")
    term.see("Field 2/2: Code")
    term.send("Escape")
    term.see("> Tokyo")
    term.send("Escape")
    assert "RESTORED" in term.see("PROMPT:0", history=True)


@pytest.mark.parametrize("full", [False, True])
def test_monitor_timer(term: Emulator, full: bool) -> None:
    term.launch("examples/monitor.py", *(["--full"] if full else []), height=22)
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


@pytest.mark.parametrize(("mode", "limit"), [("auto", 6), ("keep", 6), ("fixed", 2), ("cap", 4)])
def test_inline_content_height(term: Emulator, mode: str, limit: int) -> None:
    # The shell leaves exactly one line below its output.
    term.launch("tests/integration/growth_app.py", mode, height=6)
    term.see("height 1 row 1")
    reserved = 2 if mode == "fixed" else 1
    for key, n in (("l", 5), ("d", 2), ("b", 20), ("a", 1), ("c", 3), ("a", 1)):
        term.send(key)
        visible = min(n, limit)
        reserved = max(reserved, visible)
        screen = term.see(f"height {n} row {visible}")
        assert [r for r in screen.splitlines() if r.startswith("height ")] == [
            f"height {n} row {i}" for i in range(1, visible + 1)
        ]
        history = term.tmux("capture-pane", "-p", "-S", "-")
        assert history.startswith("1\n2\n3\n4\nBEFORE\n")
        assert history.count("height ") == visible
        assert term.tmux("display-message", "-p", "#{cursor_x} #{cursor_y}").strip() == f"0 {6 - reserved}"
    term.send("q")
    history = term.see("PROMPT:0", history=True)
    expected = "height 1 row 1\n" if mode == "keep" else ""
    assert history.rstrip() == "1\n2\n3\n4\nBEFORE\n" + expected + "RESTORED\nPROMPT:0"


@pytest.mark.parametrize(("key", "code"), [("C-c", 130), ("f", 3), ("q", 0)])
def test_inline_burst_cleanup(term: Emulator, key: str, code: int) -> None:
    term.launch("tests/integration/growth_app.py", "burst", height=8)
    screen = term.see("height 3 row 3")
    assert screen.count("height ") == 3
    term.send(key)
    history = term.see(f"PROMPT:{code}", history=True)
    assert history.rstrip() == f"1\n2\n3\n4\nBEFORE\nRESTORED\nPROMPT:{code}"


def test_growth_and_resize(term: Emulator) -> None:
    term.launch("tests/integration/growth_app.py", "keep", height=14)
    term.see("height 1 row 1")
    term.send("w")
    assert term.see("日本語").count("日") == 12
    term.tmux("resize-window", "-x", "24", "-y", "12")
    term.send("b", "a", "l")
    term.see("height 5 row 5")
    term.send("a")
    term.see("height 1 row 1")
    term.tmux("resize-window", "-x", "44", "-y", "18")
    term.see("height 1 row 1")
    term.send("e")
    history = term.see("PROMPT:0", history=True)
    assert "height 4 row 4\nRESTORED\nPROMPT:0" in history
    assert history.count("BEFORE") == 1


@pytest.mark.parametrize("full", [False, True])
def test_log_watch(term: Emulator, tmp_path: Path, full: bool) -> None:
    path = tmp_path / "watch.log"
    path.write_text("INFO starting\nWARN slow\n", encoding="utf-8")
    term.launch("examples/log_watch.py", str(path), *(["--full"] if full else []), height=22)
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


@pytest.mark.parametrize("full", [False, True])
def test_csv_window_navigation(term: Emulator, tmp_path: Path, full: bool) -> None:
    path = tmp_path / "many.csv"
    path.write_text("Name,Index\n" + "".join(f"Item{i:03d},{i}\n" for i in range(100)), encoding="utf-8")
    term.launch("examples/csv_viewer.py", str(path), *(["--full"] if full else []), height=22)
    term.see("> Find: _")
    term.send("BTab")
    screen = term.see("> Item099")
    assert "Item092" in screen and "Item091" not in screen
    term.send("Up")
    screen = term.see("> Item098")
    assert "Item091" in screen and "Item099" not in screen
    term.send("Enter")
    term.see("Field 1/2: Name")
    term.send("Escape")
    term.see("> Item098")
    term.send("Down", "Tab")
    screen = term.see("> Find: _")
    assert "Item000" in screen and "Item098" not in screen
    term.send("Escape")
    assert "RESTORED" in term.see("PROMPT:0", history=True)


@pytest.mark.parametrize("mode", ["inline", "full"])
def test_distant_edits_and_right_margin(term: Emulator, mode: str) -> None:
    term.launch("tests/integration/interval_app.py", mode)
    gap = "." * (40 if mode == "full" else 39)
    term.see(">日a" + gap + "日")
    for left, right in (("a日", "界"), ("xyz", "xy"), ("日a", "日")):
        term.send("n")
        term.see(">" + left + gap + right)
    term.send("q")
    assert "BEFORE\nRESTORED\nPROMPT:0" in term.see("PROMPT:0", history=True)


@pytest.mark.parametrize("full", [True, False])
def test_minimum_usable_width_and_recovery(term: Emulator, full: bool) -> None:
    term.launch("tests/integration/resize_app.py", "full" if full else "inline", height=12)
    term.see("> [EXIT]")
    width = 1 if full else 2
    term.tmux("resize-window", "-x", str(width), "-y", "3")
    assert_viewport(term, full, width, 3)
    term.tmux("resize-window", "-x", "46", "-y", "12")
    term.see("> [EXIT]")
    term.send("Enter")
    assert "RESTORED" in term.see("PROMPT:0", history=True)


def test_inline_checklist_reorder_and_cleanup(term: Emulator) -> None:
    term.launch("examples/checklist.py", height=12)
    term.see("> [ ] Run tests")
    term.send("Right")
    term.see("Check all supported Python")
    term.send("Space", "r", "Left")
    screen = term.see("[ ] Check links\n> [x] Run tests\nUp/Down: move")
    assert "Check all supported Python" not in screen
    term.send("Up")
    term.see("> [ ] Check links")
    term.send("Space", "q")
    history = term.see("PROMPT:0", history=True)
    assert "BEFORE\nCompleted 2 of 6 tasks.\nRESTORED\nPROMPT:0" in history
    assert "Release checklist:" not in history
