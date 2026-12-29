import os
from pathlib import Path

import pytest

from tests.support.tmux import Emulator, requires_tmux

pytestmark = [requires_tmux, pytest.mark.terminal, pytest.mark.tmux]


def test_ctrl_c(term: Emulator, tmp_path: Path) -> None:
    (tmp_path / "item").touch()
    term.launch("examples/workbench/file_picker.py", "--full", str(tmp_path))
    term.see("Find:")
    term.send("C-c")
    assert "BEFORE\nRESTORED\nPROMPT:130" in term.see("PROMPT:130", history=True)


def test_pipe_output(term: Emulator, tmp_path: Path) -> None:
    root = tmp_path / "files"
    root.mkdir()
    selected = root / "space here.txt"
    selected.touch()
    (root / "ignored.md").touch()
    output = tmp_path / "result"
    term.launch("examples/workbench/file_picker.py", "--print0", str(root), output=output)
    term.see("Find:")
    term.send("t", "x", "t")
    term.see("Files: 1")
    term.send("Tab", "Space", "Tab", "Tab", "Tab")
    term.see("› Accept")
    term.send("Enter")
    assert "BEFORE\nRESTORED\nPROMPT:0" in term.see("PROMPT:0", history=True)
    assert output.read_bytes() == os.fsencode(selected.resolve()) + b"\0"


@pytest.mark.parametrize("full", [False, True])
def test_outline_input(term: Emulator, tmp_path: Path, full: bool) -> None:
    source = tmp_path / "index.md"
    source.write_text("# Alpha\nFirst section\n## Beta\nSecond section\n", encoding="utf-8")
    term.launch("examples/workbench/outline.py", str(source), *(["--full"] if full else []), height=22)
    term.see("› Find: _")
    term.send("B", "t", "a", "Left", "Left", "e")
    term.see("Find: Beta")
    term.send("Enter")
    term.see("Preview at line 3")
    term.send("m")
    term.see("m: source")
    term.send("m")
    term.see("m: render")
    term.send("Down")
    term.see("Preview at line 4")
    term.send("Escape")
    term.see("› Find: Beta_")
    term.send("Home", "DC", "DC", "DC", "DC")
    term.see("› Find: _")
    term.send("BTab")
    term.see("›    3  Beta")
    if full:
        # Inject the SGR report a terminal would send for a primary press.
        term.tmux("send-keys", "-l", "\x1b[<0;6;4M")
        term.see("Preview at line 1")
        term.send("Escape")
        term.see("›    1  Alpha")
    term.send("Escape")
    result = term.see("PROMPT:0", history=True)
    assert "RESTORED" in result and "BEFORE" in result
    assert term.tmux("display-message", "-p", "#{mouse_standard_flag}").strip() in ("0", "")


@pytest.mark.parametrize("full", [False, True])
def test_csv_viewer(term: Emulator, tmp_path: Path, full: bool) -> None:
    data = tmp_path / "data.csv"
    data.write_text("City,Code\nTokyo,TYO\nOsaka,OSA\n", encoding="utf-8")
    term.launch("examples/workbench/csv_viewer.py", str(data), *(["--full"] if full else []), height=24)
    term.see("› Find: _")
    term.send("o", "Tab", "Right")
    term.see("› ‹ Sort: Code ›")
    term.send("Tab", "Space", "Tab")
    term.see("› Tokyo")
    term.send("Enter")
    term.see("Field 1/2: City")
    term.send("Down")
    term.see("Field 2/2: Code")
    term.send("Escape")
    term.see("› Tokyo")
    term.send("Escape")
    assert "RESTORED" in term.see("PROMPT:0", history=True)


@pytest.mark.parametrize("full", [False, True])
def test_csv_window_navigation(term: Emulator, tmp_path: Path, full: bool) -> None:
    path = tmp_path / "many.csv"
    path.write_text("Name,Index\n" + "".join(f"Item{i:03d},{i}\n" for i in range(100)), encoding="utf-8")
    term.launch("examples/workbench/csv_viewer.py", str(path), *(["--full"] if full else []), height=22)
    term.see("› Find: _")
    term.send("BTab")
    screen = term.see("› Item099")
    assert "Item092" in screen and "Item091" not in screen
    term.send("Up")
    screen = term.see("› Item098")
    assert "Item091" not in screen and "Item099" in screen
    term.send("Enter")
    background = term.see("Field 1/2: Name")
    assert "Item000" not in background and "Item098" in background
    term.send("Escape")
    assert "Item099" in term.see("› Item098")
    term.send("Down", "Tab")
    screen = term.see("› Find: _")
    assert "Item092" in screen and "Item099" in screen and "Item000" not in screen
    term.send("Escape")
    assert "RESTORED" in term.see("PROMPT:0", history=True)


@pytest.mark.parametrize("full", [False, True])
def test_markdown_editor_paste_and_accept(term: Emulator, tmp_path: Path, full: bool) -> None:
    output = tmp_path / "accepted.md"
    term.launch(
        "examples/workbench/markdown_editor.py", "--output", str(output), *(["--full"] if full else []), height=28
    )
    term.see("Release plan")
    term.send("C-a")
    term.tmux("set-buffer", "# Draft\n- [x] Pasted")
    term.tmux("paste-buffer", "-p")
    term.see("Pasted")
    term.send("Tab", "Tab", "Enter")
    assert "RESTORED" in term.see("PROMPT:0", history=True)
    assert output.read_text() == "# Draft\n- [x] Pasted"


@pytest.mark.parametrize("full", [False, True])
def test_caret_does_not_split_a_word(term: Emulator, tmp_path: Path, full: bool) -> None:
    path = tmp_path / "draft.md"
    path.write_text("Check airport codes", encoding="utf-8")
    term.launch("examples/workbench/markdown_editor.py", str(path), *(["--full"] if full else []), height=24)
    term.see("› Check airport codes_")
    term.send("Left", "Left", "Left", "Left")
    term.see("› Check airport codes ")
    term.send("X")
    term.see("› Check airport cXodes")
    term.send("Escape")
    term.see("PROMPT:0", history=True)
    assert path.read_text() == "Check airport codes"
