import pytest

from tests.emulator import Emulator, requires_tmux


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
@pytest.mark.parametrize("args", [(), ("--inline",)])
def test_interrupt_restores_terminal(term: Emulator, args: tuple[str, ...]) -> None:
    term.launch("gallery", *args, height=24)
    term.see("Layouts")
    term.send("C-c")
    history = term.see("PROMPT:130", history=True)
    assert "BEFORE\nRESTORED\nPROMPT:130" in history
    assert "Traceback" not in history
    assert term.tmux("display-message", "-p", "#{cursor_flag} #{alternate_on}").strip() == "1 0"


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_gallery(term: Emulator) -> None:
    term.launch("gallery", height=24)
    term.see("Layouts")
    term.send("C-r")
    term.see("Browse examples")
    term.send("Down", "Enter", "C-t")
    term.see("Light")
    term.send("C-g")
    term.see("def buttons")
    term.send("C-g", "C-p", "C-p")
    term.see("Workflows")
    term.send("C-g")
    term.see("def task_editor")
    term.send("C-g")
    term.see("Open checklist")
    term.send("Down", "Enter")
    term.see("Run tests")
    term.send("a")
    term.see("Task: ")
    term.send("D", "o", "n", "e", "Enter")
    term.see("○ Done")
    term.send("Escape")
    term.see("Checklist closed")
    term.send("Escape")
    term.see("PROMPT:0")
