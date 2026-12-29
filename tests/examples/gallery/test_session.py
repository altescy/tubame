import pytest

from tests.support.tmux import Emulator, requires_tmux


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_gallery(term: Emulator) -> None:
    term.launch("examples.gallery", height=24)
    term.see("Layouts")
    term.send("C-r")
    term.see("Browse examples")
    term.send("Down", "Enter", "C-t")
    term.see("Light")
    term.send("C-g")
    term.see("def buttons")
    term.send("C-g", "C-p", "C-p")
    term.see("Workflows")
    term.send("Down", "Enter")
    term.see("Run tests")
    term.send("Escape")
    term.see("Checklist closed")
    term.send("Escape")
    term.see("PROMPT:0")
