import pytest

from tests.support.tmux import Emulator, requires_tmux

pytestmark = [requires_tmux, pytest.mark.terminal, pytest.mark.tmux]


@pytest.mark.parametrize("args", [(), ("--full",)])
def test_checklist_reorder_and_cleanup(term: Emulator, args: tuple[str, ...]) -> None:
    term.launch("examples/gallery/checklist.py", *args, height=12)
    term.see("› ○ Run tests")
    term.send("Right")
    term.see("Check all supported Python")
    term.send("Space", "r", "Left")
    screen = term.see("○ Check links\n› ✓ Run tests\nUp/Down: move")
    assert "Check all supported Python" not in screen
    term.send("Up")
    term.see("› ○ Check links")
    term.send("Space", "q")
    history = term.see("PROMPT:0", history=True)
    assert "BEFORE\nCompleted 2 of 6 tasks.\nRESTORED\nPROMPT:0" in history
    assert "Release checklist:" not in history


@pytest.mark.parametrize("args", [(), ("--full",)])
def test_two_searches(term: Emulator, args: tuple[str, ...]) -> None:
    term.launch("examples/gallery/dual_picker.py", *args, height=12)
    term.see("Destination")
    term.send("k", "Tab", "l", "C-r")
    term.see("London, Lyon")
    screen = term.see("Kyoto, Kobe")
    assert screen.index("Destination") < screen.index("Origin")
    term.send("Enter", "C-t")
    term.see("Selected: London")
    term.send("C-t", "Escape")
    assert "RESTORED" in term.see("PROMPT:0", history=True)


@pytest.mark.parametrize("args", [(), ("--full",)])
def test_note_modal_return(term: Emulator, args: tuple[str, ...]) -> None:
    term.launch("examples/gallery/note.py", *args, height=14)
    term.see("Review (empty)")
    term.send("Tab")
    term.see("› Quit")
    term.send("C-e", "abcdefghijklmnopqrstuvw", "Up", "X")
    term.see("aXbcd")
    term.send("Tab", "Enter", "Tab")
    term.see("› Clear")
    term.send("Enter")
    term.see("Clear this note?")
    term.send("Escape")
    term.see("› Clear")
    term.send("Escape")
    term.see("› Review")
    term.send("Escape")
    assert "RESTORED" in term.see("PROMPT:0", history=True)


@pytest.mark.parametrize("args", [(), ("--full",)])
def test_route_validation_and_submit(term: Emulator, args: tuple[str, ...]) -> None:
    term.launch("examples/gallery/trip.py", *args, height=14)
    term.see("Plan a route")
    term.send("Tab", "Enter")
    term.see("! Enter a departure city.")
    term.send("Osaka", "Enter")
    term.see("! Enter an arrival city.")
    term.send("Tokyo", "Enter")
    term.see("Route: Osaka to Tokyo\nRESTORED\nPROMPT:0", history=True)


@pytest.mark.parametrize("args", [(), ("--inline",)])
def test_gallery_guided_tour(term: Emulator, args: tuple[str, ...]) -> None:
    term.launch("examples.gallery", *args, height=24)
    term.see("One day drives two panels.")
    term.tmux("resize-window", "-x", "85", "-y", "24")
    term.see("How do views fit together?")
    term.send("Down", "Enter")
    screen = term.see("Day 2 of 5")
    assert "Try this" in screen and "Built with" in screen
    term.send("C-g")
    term.see("def layouts")
    term.send("C-g")
    term.see("Day 2 of 5")
    term.send("Escape")
    assert "RESTORED" in term.see("PROMPT:0", history=True)
