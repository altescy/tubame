"""Full-screen scenarios in an isolated emulator."""

import time
from pathlib import Path

import pytest

from tests.conftest import run
from tests.emulator import Emulator, requires_tmux


def until_gone(term: Emulator, text: str) -> None:
    """Wait for a dialog to leave the screen; a lone Escape resolves lazily."""
    deadline = time.monotonic() + 5
    while text in term.tmux("capture-pane", "-p"):
        if time.monotonic() > deadline:
            pytest.fail(f"Still showing {text!r}")
        time.sleep(0.02)


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_narrow_panel_and_diff(term: Emulator, repo: Path) -> None:
    term.launch("gitstage", str(repo), width=46, height=20)
    term.see("[1] Files")
    term.see("Tab diff")
    term.send("Tab")
    term.see("+revised")
    term.send("Tab")
    term.see("[2] Branches")
    term.send("l")
    term.see("checkout")
    term.send("q")
    term.see("PROMPT:0")


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_interactive_rebase_plan(term: Emulator, repo: Path) -> None:
    run(repo, "commit", "-am", "first")
    run(repo, "add", "draft notes.md")
    run(repo, "commit", "-m", "second")
    term.launch("gitstage", str(repo), width=94, height=23)
    term.see("Working tree clean")
    term.send("3", "j", "i")
    term.see("Interactive rebase")
    term.send("j", "f")
    term.see("Enter to review")
    term.send("Enter")
    term.see("Rewrite 2 commits")
    term.send("Tab", "Enter")
    term.see("Rebased 2 commits")
    term.send("q")
    term.see("PROMPT:0")


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_stage_one_line(term: Emulator, repo: Path) -> None:
    (repo / "hello.txt").write_bytes(b"original\nfirst\nsecond\n")
    term.launch("gitstage", str(repo), width=90, height=20)
    term.see("Enter hunks")
    term.send("Enter", "Enter")
    term.see("Line 1/2")
    term.send("j")
    term.see("Line 2/2")
    term.send("Space")
    term.see("Staged selected lines of hello.txt")
    term.see("Staged changes")
    term.send("q")
    term.see("PROMPT:0")


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_review_hunk(term: Emulator, repo: Path) -> None:
    term.launch("gitstage", str(repo), width=100, height=20)
    term.see("Enter hunks")
    term.send("Enter")
    term.see("Hunk 1/1")
    term.send("Space")
    term.see("Staged hunk 1 of hello.txt")
    term.send("q")
    term.see("PROMPT:0")


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_stage_and_commit(term: Emulator, repo: Path) -> None:
    term.launch("gitstage", str(repo), width=100, height=20)
    term.see("Unstaged changes")
    term.send("Space")
    term.see("Staged hello.txt")
    term.send("c")
    term.see("Commit message")
    term.send("A", "d", "d", " ", "h", "e", "l", "l", "o")
    term.send("Enter")
    term.see("[main ")
    term.send("q")
    term.see("PROMPT:0")


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_help_and_cancel(term: Emulator, repo: Path) -> None:
    term.launch("gitstage", str(repo), width=100, height=20)
    term.see("Unstaged changes")
    term.send("Space")
    term.see("Staged hello.txt")
    term.send("?")
    term.see("Keybindings")
    term.send("Escape")
    until_gone(term, "Keybindings")
    term.send("c")
    term.see("Commit message")
    term.send("Escape")
    until_gone(term, "Commit message")
    term.send("q")
    term.see("PROMPT:0")


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_stage_everything(term: Emulator, repo: Path) -> None:
    term.launch("gitstage", str(repo), width=100, height=20)
    term.see("Unstaged changes")
    term.send("a")
    term.see("Staged everything")
    term.send("q")
    term.see("PROMPT:0")


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_open_commit_files(term: Emulator, repo: Path) -> None:
    term.launch("gitstage", str(repo), width=100, height=20)
    term.see("Unstaged changes")
    term.send("3")
    term.see("Commits")
    term.send("Enter")
    term.see("Patch · hello.txt")
    term.send("Escape")
    term.see("[3] Commits")
    term.send("q")
    term.see("PROMPT:0")


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_push_fetch_and_pull(term: Emulator, repo: Path) -> None:
    bare = repo.parent / "remote.git"
    run(repo, "init", "-q", "--bare", str(bare))
    run(repo, "remote", "add", "origin", str(bare))
    term.launch("gitstage", str(repo), width=100, height=20)
    term.see("Unstaged changes")
    term.send("P")
    term.see("Pushed main to a new upstream")
    peer = repo.parent / "peer"
    run(repo.parent, "clone", "-q", str(bare), "peer")
    run(peer, "config", "user.email", "peer@example.com")
    run(peer, "config", "user.name", "Peer")
    (peer / "peer.txt").write_text("peer\n")
    run(peer, "add", ".")
    run(peer, "commit", "-q", "-m", "peer work")
    run(peer, "push", "-q")
    term.send("f")
    term.see("Fetched")
    term.send("p")
    term.see("Pulled into main")
    term.send("q")
    term.see("PROMPT:0")


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_switch_branches(term: Emulator, repo: Path) -> None:
    run(repo, "checkout", "-q", "-b", "topic")
    (repo / "topic.txt").write_text("t\n")
    run(repo, "add", "topic.txt")
    run(repo, "commit", "-q", "-m", "topic work")
    run(repo, "checkout", "-q", "main")
    term.launch("gitstage", str(repo), width=100, height=20)
    term.see("Unstaged changes")
    term.send("2")
    term.see("Branches")
    term.see("topic work")
    term.send("Space")
    term.see("Checked out topic")
    term.send("1")
    term.see("Unstaged changes")
    term.send("q")
    term.see("PROMPT:0")


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_editor_releases_and_restores_terminal(term: Emulator, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import shlex
    import sys

    command = "import sys, pathlib, termios; assert termios.tcgetattr(0)[3] & termios.ICANON; pathlib.Path(sys.argv[1]).write_text('edited\\n')"
    monkeypatch.setenv("VISUAL", shlex.join([sys.executable, "-c", command]))
    term.launch("gitstage", str(repo), width=96, height=24)
    term.see("+revised")
    term.send("e")
    term.see("+edited")
    term.send("q")
    term.see("RESTORED")
    term.see("PROMPT:0")
