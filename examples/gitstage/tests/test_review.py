"""Review real Git patches through Tubame's public headless driver."""

import asyncio
from pathlib import Path

from tubame.core import KeyCode

from gitstage.repository import cli, previews, queries, records, working_tree
from tests.conftest import run
from tests.support import open_screen


def test_review_and_reverse_only_the_second_hunk(repo: Path) -> None:
    path = repo / "hello.txt"
    middle = b"".join(f"line {i}\n".encode() for i in range(18))
    original = b"-- title\n" + middle + b"old\n"
    path.write_bytes(original)
    run(repo, "commit", "-qam", "two regions")
    edited = b"++ title\n" + middle + b"new\tvalue"
    path.write_bytes(edited)
    screen = open_screen(repo, columns=80)
    screen.expect_text("Enter hunks")
    screen.press(KeyCode.ENTER)
    screen.expect_text("Hunk 1/2")
    screen.expect_text("--- title")
    screen.expect_text("+++ title")
    screen.press("]", "[", "]")
    screen.expect_text("Hunk 2/2")
    screen.expect_text("+new")
    screen.press("a")
    assert not screen.jobs
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(repo, "show", ":hello.txt") == b"-- title\n" + middle + b"new\tvalue"
    assert screen.state.model.pick == (records.UNSTAGED, "hello.txt")
    assert screen.state.model.hunk is None
    screen.press("j")
    asyncio.run(screen.run_job(key="diff"))
    screen.press(KeyCode.ENTER)
    screen.expect_text("Space unstage")
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(repo, "show", ":hello.txt") == original
    assert path.read_bytes() == edited


def test_stale_review_refuses_to_stage(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press(KeyCode.ENTER)
    screen.expect_text("stage hunk")
    (repo / "hello.txt").write_text("external edit\n")
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    screen.expect_text("out of date")
    assert not queries.read(repo).staged
    screen.press("r")
    asyncio.run(screen.run_job(key="refresh"))
    asyncio.run(screen.run_job(key="diff"))
    screen.expect_text("+external edit")
    assert screen.state.model.hunk is None


def test_leave_review_without_mutating(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press(KeyCode.ENTER, KeyCode.ESCAPE)
    assert screen.state.model.panel == "side"
    screen.press("j")
    asyncio.run(screen.run_job(key="diff"))
    screen.press(KeyCode.ENTER)
    screen.expect_text("No selectable hunks")
    assert screen.state.model.hunk is None
    assert not screen.jobs


def test_literal_path_on_unborn_branch(tmp_path: Path) -> None:
    run(tmp_path, "init", "-q")
    for name in ("file[1]", "file1"):
        (tmp_path / name).write_text(name)
    entry = next(e for e in queries.read(tmp_path).untracked if e.path == "file[1]")
    working_tree.stage(tmp_path, entry)
    (staged,) = queries.read(tmp_path).staged
    assert staged.path == entry.path
    assert "+file[1]" in previews.diff(tmp_path, staged).lines
    working_tree.unstage(tmp_path, staged)
    assert not queries.read(tmp_path).staged
    assert (tmp_path / entry.path).read_text() == entry.path
