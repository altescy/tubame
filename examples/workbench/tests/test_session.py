from pathlib import Path

import pytest

from tests.emulator import Emulator, requires_tmux


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_workbench(term: Emulator, tmp_path: Path) -> None:
    source = tmp_path / "cities.csv"
    source.write_text("City,Code\nTokyo,TYO\nParis,CDG\n")
    output = tmp_path / "brief.md"
    term.launch("workbench", str(tmp_path), "--output", str(output), height=31)
    term.see("WORKBENCH")
    term.send("xyz")
    term.see("No matches")
    term.send("C-l", "Tab", "Enter")
    term.see("2 of 2")
    term.send("TYO")
    term.see("1 of 2")
    term.send("C-r")
    term.see("Browse headings")
    term.send("C-f")
    term.see("Find:")
    term.send("Escape")
    term.see("› # cities.csv")
    term.send("C-e", "Tab", "Tab", "Enter")
    term.see("PROMPT:0")
    assert "Tokyo" in output.read_text() and "Paris" not in output.read_text()


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_return_from_table_preserves_file_filter(term: Emulator, tmp_path: Path) -> None:
    (tmp_path / "cities.csv").write_text("City\nTokyo\nParis\n")
    (tmp_path / "notes.md").write_text("# Notes")
    term.launch("workbench", str(tmp_path), height=31)
    term.see("2 / 2 files")
    term.send("cities")
    term.see("1 / 2 files")
    term.send("Enter")
    term.see("2 of 2")
    term.send("Escape")
    term.see("1 / 2 files")
    term.send("Escape")
    term.see("PROMPT:0")
