import time

import pytest

from tests.support.tmux import Emulator, requires_tmux
from tubame import FullScreen, Inline

from .apps.resize_app import app as resize_app

pytestmark = [requires_tmux, pytest.mark.terminal, pytest.mark.tmux]


@pytest.mark.parametrize("mode", ["inline", "full"])
def test_async_picker(term: Emulator, mode: str) -> None:
    term.launch("tests/integration/terminal/apps/picker_app.py", mode)
    term.see("Find:")
    term.send("!")
    term.see("offline")
    term.send("BSpace", "e", "l")
    term.see("Elixir")
    term.send("Tab", "Space", "Tab", "Tab")
    assert "Selected: Elm" in term.see("› Accept")
    term.send("Enter")
    assert "BEFORE\nPicked: Elm\nRESTORED\nPROMPT:0" in term.see("PROMPT:0", history=True)
    assert term.tmux("display-message", "-p", "#{cursor_flag}").strip() == "1"


def test_retained_inline(term: Emulator) -> None:
    term.launch("tests/integration/terminal/apps/picker_app.py", "keep")
    term.see("Find:")
    term.send("Tab", "Enter")
    screen = term.see("PROMPT:0", history=True)
    assert "BEFORE\n  Find:" in screen
    assert "› Accept\nPicked:\nRESTORED" in screen


def test_resize_inline_cleanup(term: Emulator) -> None:
    term.launch("tests/integration/terminal/apps/picker_app.py", "inline", height=10)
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
    term.launch("tests/integration/terminal/apps/resize_app.py", mode, height=21)
    term.see("› EXIT")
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
    assert visible.count("› EXIT") == int(mode == "keep")
    history = term.tmux("capture-pane", "-p", "-S", "-")
    assert history.count("BEFORE") == 1
    if full:
        assert "› EXIT" not in history


@pytest.mark.parametrize("mode", ["full", "inline", "keep"])
def test_resize_bursts(term: Emulator, mode: str) -> None:
    term.launch("tests/integration/terminal/apps/resize_app.py", mode, height=21)
    term.see("› EXIT")
    assert_viewport(term, mode == "full", 46, 21)
    # Let the application remove the old frame before tmux reflows it
    # through several sizes without giving the PTY a turn to run.
    for width in (68, 72, 68):
        term.tmux("resize-window", "-x", "88", "-y", "19")
        if mode != "full":
            deadline = time.monotonic() + 3
            while "› EXIT" in term.tmux("capture-pane", "-p"):
                if time.monotonic() > deadline:
                    pytest.fail("Inline frame was not suspended on resize")
        commands: list[str] = []
        for w, h in [(40, 13), (21, 8), (107, 31), (39, 14), (width, 20)]:
            if commands:
                commands.append(";")
            commands.extend(("resize-window", "-x", str(w), "-y", str(h)))
        term.tmux(*commands)
        assert_viewport(term, mode == "full", width, 20)
    term.send("Enter")
    result = term.see("PROMPT:0")
    assert "RESTORED" in result
    assert result.count("› EXIT") == int(mode == "keep")


@pytest.mark.parametrize(("mode", "limit"), [("auto", 6), ("keep", 6), ("fixed", 2), ("cap", 4)])
def test_inline_content_height(term: Emulator, mode: str, limit: int) -> None:
    # The shell leaves exactly one line below its output.
    term.launch("tests/integration/terminal/apps/growth_app.py", mode, height=6)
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
    term.launch("tests/integration/terminal/apps/growth_app.py", "burst", height=8)
    screen = term.see("height 3 row 3")
    assert screen.count("height ") == 3
    term.send(key)
    history = term.see(f"PROMPT:{code}", history=True)
    assert history.rstrip() == f"1\n2\n3\n4\nBEFORE\nRESTORED\nPROMPT:{code}"


def test_growth_and_resize(term: Emulator) -> None:
    term.launch("tests/integration/terminal/apps/growth_app.py", "keep", height=14)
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


@pytest.mark.parametrize("mode", ["inline", "full"])
def test_distant_edits_and_right_margin(term: Emulator, mode: str) -> None:
    term.launch("tests/integration/terminal/apps/interval_app.py", mode)
    gap = "." * (40 if mode == "full" else 39)
    term.see(">日a" + gap + "日")
    for left, right in (("a日", "界"), ("xyz", "xy"), ("日a", "日")):
        term.send("n")
        term.see(">" + left + gap + right)
    term.send("q")
    assert "BEFORE\nRESTORED\nPROMPT:0" in term.see("PROMPT:0", history=True)


@pytest.mark.parametrize("full", [True, False])
def test_minimum_usable_width_and_recovery(term: Emulator, full: bool) -> None:
    term.launch("tests/integration/terminal/apps/resize_app.py", "full" if full else "inline", height=12)
    term.see("› EXIT")
    width = 1 if full else 2
    term.tmux("resize-window", "-x", str(width), "-y", "3")
    assert_viewport(term, full, width, 3)
    term.tmux("resize-window", "-x", "46", "-y", "12")
    term.see("› EXIT")
    term.send("Enter")
    assert "RESTORED" in term.see("PROMPT:0", history=True)


def test_no_color_preserves_button_boundaries(term: Emulator, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    term.launch("tests/integration/terminal/apps/resize_app.py", "full")
    term.see("›[EXIT]")
    term.send("Enter")
    term.see("PROMPT:0")
