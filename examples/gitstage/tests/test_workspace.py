"""Cross the terminal boundary only after the view has returned Done."""

import asyncio
import shlex
import sys
from pathlib import Path

import pytest
from tubame.core import KeyCode

from gitstage import watch
from gitstage.main import edit_file
from gitstage.messages import Action
from gitstage.repository import cli, operations, previews, queries
from tests.conftest import run
from tests.support import open_screen


def test_tree_expands_and_jumps(repo: Path) -> None:
    (repo / "src").mkdir()
    (repo / "src/a").write_text("new")
    screen = open_screen(repo, rows=24)
    screen.press("t")
    screen.expect_text("Changed paths")
    screen.press(" ")
    screen.expect_text("a  [untracked]")
    screen.press(KeyCode.DOWN, KeyCode.ENTER)
    assert screen.state.model.pick == ("untracked", "src/a")
    assert screen.state.model.modal is None
    screen.press("t", KeyCode.ESCAPE)
    assert screen.state.model.modal is None


@pytest.mark.parametrize("stale", [False, True])
def test_tree_directory_stage(repo: Path, stale: bool) -> None:
    (repo / "[x]").mkdir()
    (repo / "[x]/a").write_text("new")
    screen = open_screen(repo, rows=24)
    screen.press("t", KeyCode.ENTER)
    screen.expect_text("Stage 1 working")
    if stale:
        (repo / "[x]/b").write_text("other")
    screen.press(KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(repo, "diff", "--cached", "--name-only") == (b"" if stale else b"[x]/a\n")
    if stale:
        screen.expect_text("Directory contents changed")


def test_background_read_preserves_review_and_updates_same_path(repo: Path) -> None:
    screen = open_screen(repo)
    assert watch.subscriptions(screen.state.model)
    (repo / "hello.txt").write_text("outside\n")
    screen.send(Action.POLL)
    screen.press(KeyCode.ENTER)
    assert not watch.subscriptions(screen.state.model)
    asyncio.run(screen.run_job(key="watch-read"))
    screen.expect_text("+revised")
    screen.press(KeyCode.ESCAPE)
    screen.send(Action.POLL)
    asyncio.run(screen.run_job(key="watch-read"))
    screen.expect_text("+outside")
    (repo / "hello.txt").write_text("original\n")
    screen.send(Action.POLL)
    asyncio.run(screen.run_job(key="watch-read"))
    assert screen.state.model.pick == ("untracked", "draft notes.md")


def test_editor_uses_raw_path_and_rejects_links(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    screen = open_screen(repo)
    screen.press("j", "e")
    assert screen.done and screen.state.model.edit == b"draft notes.md"
    program = "import pathlib, sys; pathlib.Path(sys.argv[1]).write_text('edited')"
    monkeypatch.setenv("VISUAL", shlex.join([sys.executable, "-c", program]))
    edit_file(repo, screen.state.model.edit)
    assert (repo / "draft notes.md").read_text() == "edited"
    (repo / "link").symlink_to(repo / "hello.txt")
    with pytest.raises(OSError, match="regular"):
        edit_file(repo, b"link")


def test_stale_stash_cannot_be_applied_or_dropped(repo: Path) -> None:
    run(repo, "stash", "push", "-u", "-m", "first")
    original = queries.stashes(repo)[0]
    (repo / "hello.txt").write_text("other")
    run(repo, "stash", "push", "-m", "second")
    for operation in (previews.stash_patch, operations.pop_stash, operations.drop_stash):
        with pytest.raises(OSError, match="changed"):
            operation(repo, original)
    assert len(queries.stashes(repo)) == 2
    assert (repo / "hello.txt").read_text() == "original\n"


def test_files_scroll_across_sections_after_resize(repo: Path) -> None:
    for i in range(35):
        (repo / f"file-{i:02}").write_text("new")
    run(repo, "add", "file-00", "file-01")
    screen = open_screen(repo, rows=18)
    screen.press("j", "j")
    screen.expect_focus("status", "staged:file-01")
    screen.press("j")
    screen.expect_focus("status", "untracked:draft notes.md")
    screen.resize(columns=74, rows=22)
    for _ in range(33):
        screen.press("j")
    screen.expect_focus("status", "untracked:file-34")
    screen.expect_text("file-34")
    screen.press("k")
    screen.expect_focus("status", "untracked:file-33")
    screen.expect_text("file-33")
