"""History and conflict workflows use temporary local repositories."""

import asyncio
import subprocess
from pathlib import Path

import pytest
from tubame.core import KeyCode

from gitstage.repository import cli, queries, working_tree
from gitstage.repository.conflicts import Choice, Conflict
from tests.conftest import run
from tests.support import open_screen


def test_branch_at_older_commit_keeps_head_index_and_worktree(repo: Path) -> None:
    base = cli.git(repo, "rev-parse", "HEAD")
    run(repo, "commit", "-am", "next")
    run(repo, "add", "draft notes.md")
    (repo / "hello.txt").write_text("in progress")
    before = cli.git(repo, "status", "--porcelain")
    screen = open_screen(repo, rows=24)
    screen.press("3", "j", "n")
    screen.expect_focus("create", "name")
    screen.expect_text("stay on current branch")
    screen.press("o", "l", "d", KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(repo, "rev-parse", "refs/heads/old") == base
    assert cli.git(repo, "branch", "--show-current") == b"main\n"
    assert cli.git(repo, "status", "--porcelain") == before
    assert (repo / "hello.txt").read_text() == "in progress"
    assert screen.state.model.pick == ("commit", screen.state.model.snapshot.commits[1].sha)


@pytest.fixture
def conflict(repo: Path) -> Path:
    run(repo, "commit", "-am", "main change")
    run(repo, "checkout", "-b", "other", "HEAD^")
    (repo / "hello.txt").write_text("other\n")
    run(repo, "commit", "-am", "other change")
    run(repo, "checkout", "main")
    (repo / ".gitattributes").write_text("hello.txt conflict-marker-size=5\n")
    merge = subprocess.run(["git", "merge", "other"], cwd=repo, capture_output=True, check=False)
    assert merge.returncode == 1
    return repo


@pytest.mark.parametrize(("key", "expected"), [("o", b"revised\n"), ("t", b"other\n"), ("b", b"revised\nother\n")])
def test_resolve_in_app(conflict: Path, key: str, expected: bytes) -> None:
    screen = open_screen(conflict, rows=24)
    path = conflict / "hello.txt"
    original = path.read_bytes()
    screen.press(KeyCode.ENTER)
    screen.expect_text("Conflict 1/1")
    screen.press(key, KeyCode.ENTER)
    screen.expect_text("Review result")
    screen.press(KeyCode.ENTER)
    screen.expect_text("Replace hello.txt")
    assert path.read_bytes() == original and queries.unmerged(conflict)
    screen.press(KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    assert not queries.unmerged(conflict)
    assert path.read_bytes() == expected == cli.git(conflict, "show", ":hello.txt")


def test_two_blocks_can_be_revisited_then_cancelled(conflict: Path) -> None:
    path = conflict / "hello.txt"
    original = path.read_bytes() * 2
    path.write_bytes(original)
    screen = open_screen(conflict)
    screen.press(KeyCode.ENTER, "o")
    screen.expect_text("Conflict 2/2")
    screen.press("t", "[")
    screen.expect_text("1/2 · ours")
    screen.press("b", KeyCode.ENTER, KeyCode.ENTER, KeyCode.ESCAPE)
    screen.expect_text("Review result")
    screen.press(KeyCode.ESCAPE, KeyCode.ESCAPE)
    assert screen.state.model.resolution is None
    assert not screen.jobs
    assert path.read_bytes() == original and queries.unmerged(conflict)


def test_refuse_stale_resolution(conflict: Path) -> None:
    screen = open_screen(conflict)
    screen.press(KeyCode.ENTER, "t", KeyCode.ENTER, KeyCode.ENTER)
    path = conflict / "hello.txt"
    path.write_bytes(b"external edits\n")
    screen.press(KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    screen.expect_text("Conflict changed")
    assert path.read_bytes() == b"external edits\n"
    assert queries.unmerged(conflict)


def test_diff3_preserves_bytes_and_never_keeps_the_base() -> None:
    data = b"head\r\n<<<<< A\r\n\tA\r\n||||| base\r\nbase\r\n=====\r\nB\r\n>>>>> B\r\ntail"
    conflict = Conflict(b"", data, 5)
    assert conflict.result((Choice.BOTH,)) == b"head\r\n\tA\r\nB\r\ntail"
    assert not Conflict(b"", data.replace(b"=====", b"==="), 5).blocks
    assert not Conflict(b"", data.replace(b"base\r\n=====", b"<<<<< A\r\n====="), 5).blocks


def test_markers_block_staging_and_bulk_operations(conflict: Path) -> None:
    screen = open_screen(conflict)
    screen.expect_text("UU hello.txt")
    screen.expect_text("<<<<< HEAD")
    screen.press(" ")
    screen.expect_text("Edit the conflict markers")
    assert not screen.jobs
    for operation in (working_tree.stage_all, working_tree.unstage_all):
        with pytest.raises(OSError, match="Resolve conflicts"):
            operation(conflict)
    assert queries.unmerged(conflict)


def test_review_resolution_then_cancel_and_confirm(conflict: Path) -> None:
    screen = open_screen(conflict)
    path = conflict / "hello.txt"
    path.write_bytes(b"combined\n")
    screen.press("r")
    asyncio.run(screen.run_job(key="refresh"))
    asyncio.run(screen.run_job(key="diff"))
    screen.expect_text("Review resolution")
    screen.expect_text("combined")
    screen.press(" ")
    screen.expect_text("Stage hello.txt as resolved?")
    screen.press(KeyCode.ESCAPE)
    assert queries.unmerged(conflict)
    screen.press(" ", KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    assert not queries.unmerged(conflict)
    assert cli.git(conflict, "show", ":hello.txt") == path.read_bytes() == b"combined\n"
    assert not screen.state.model.snapshot.conflicts


def test_stale_resolution_does_not_stage_another_edit(conflict: Path) -> None:
    path = conflict / "hello.txt"
    path.write_bytes(b"reviewed\n")
    screen = open_screen(conflict)
    screen.press(" ")
    path.write_bytes(b"unreviewed\n")
    screen.press(KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    screen.expect_text("Conflict changed")
    assert queries.unmerged(conflict)
    assert path.read_bytes() == b"unreviewed\n"
