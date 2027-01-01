"""Review real local rewrites through Pilot; never touch the checkout under test."""

import asyncio
from pathlib import Path

import pytest
from tubame.core import KeyCode

from gitstage.repository import cli, history, queries
from tests.conftest import run
from tests.support import open_screen


@pytest.fixture
def series(repo: Path) -> Path:
    run(repo, "commit", "-am", "first")
    run(repo, "add", "draft notes.md")
    run(repo, "commit", "-m", "second", "-m", "keep this body")
    return repo


def test_reorder_and_recover_previous_tip(series: Path) -> None:
    tip = cli.git(series, "rev-parse", "HEAD").strip().decode()
    before = cli.git(series, "rev-parse", "HEAD^{tree}")
    screen = open_screen(series, rows=24)
    screen.press("3", "j", "i")
    screen.expect_text("Interactive rebase")
    screen.expect_text("Oldest first")
    screen.press("J")
    screen.expect_text("Enter to review")
    screen.press(KeyCode.ENTER)
    screen.expect_text("Rewrite 2 commits")
    assert cli.git(series, "rev-parse", "HEAD").strip().decode() == tip
    screen.press(KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    screen.expect_text("Rebased 2 commits")
    assert cli.git(series, "log", "--format=%s") == b"first\nsecond\nbase\n"
    assert cli.git(series, "rev-parse", "HEAD^{tree}") == before
    assert cli.git(series, "rev-parse", f"refs/gitstage/undo/{tip}").strip().decode() == tip


def test_fixup_and_cancel(series: Path) -> None:
    screen = open_screen(series)
    screen.press("3", "j", "i", "f", KeyCode.ENTER)
    screen.expect_text("first commit must be picked")
    assert screen.state.model.confirm is None
    screen.press("f", "j", "f", KeyCode.ENTER, KeyCode.ESCAPE)
    screen.expect_text("Interactive rebase")
    screen.press(KeyCode.ESCAPE)
    assert screen.state.model.plan is None
    assert len(queries.commits(series)) == 3
    screen.press("i", "j", "f", KeyCode.ENTER, KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(series, "log", "--format=%s") == b"first\nbase\n"
    assert not queries.read(series).changed_count


def test_reword_keeps_body_and_tree(series: Path) -> None:
    tree = cli.git(series, "rev-parse", "HEAD^{tree}")
    screen = open_screen(series)
    screen.press("3", "e")
    screen.expect_text("Reword latest commit")
    screen.press(KeyCode.END, "!", KeyCode.ENTER)
    screen.expect_text("Rewrite the latest commit subject?")
    screen.press(KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(series, "log", "-1", "--format=%B").strip() == b"second!\n\nkeep this body"
    assert cli.git(series, "rev-parse", "HEAD^{tree}") == tree


def test_dirty_published_and_stale_ranges_are_rejected(series: Path) -> None:
    snapshot = queries.read(series)
    plan = history.Plan.start(snapshot, snapshot.commits[1].sha).move(1, reorder=True)
    path = series / "untracked"
    path.write_bytes(b"preserve")
    with pytest.raises(OSError, match="stash"):
        history.apply(series, plan)
    assert path.read_bytes() == b"preserve"
    path.unlink()
    run(series, "update-ref", "refs/remotes/origin/main", "HEAD^")
    with pytest.raises(OSError, match="remote-tracking"):
        history.apply(series, plan)
    run(series, "commit", "--allow-empty", "-m", "external")
    with pytest.raises(OSError, match="changed"):
        history.apply(series, plan)
    assert len(queries.commits(series)) == 4


@pytest.mark.parametrize("abort", [True, False])
def test_rebase_pause_and_recovery(series: Path, abort: bool) -> None:
    (series / "draft notes.md").write_text("later\n")
    run(series, "commit", "-am", "dependent")
    original = cli.git(series, "rev-parse", "HEAD")
    screen = open_screen(series, rows=24)
    screen.press("3", "j", "i", "J", KeyCode.ENTER, KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    screen.expect_text("Rebase paused")
    assert screen.state.model.snapshot.rebase
    if abort:
        screen.press("A")
        screen.expect_text("Abort rebase?")
    else:
        screen.press("C")
        screen.expect_text("Resolve and stage")
        # Modify/delete conflicts require an explicit file decision outside Gitstage.
        run(series, "add", "draft notes.md")
        screen.press("r")
        asyncio.run(screen.run_job(key="refresh"))
        screen.press("C")
        screen.expect_text("Continue the rebase")
    screen.press(KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    if abort:
        assert cli.git(series, "rev-parse", "HEAD") == original
        assert not queries.read(series).rebase
    else:
        assert cli.git(series, "log", "-1", "--format=%s").strip() == b"dependent"
        assert queries.read(series).conflicts
        asyncio.run(screen.run_job(key="diff"))
        screen.press(KeyCode.ENTER, "t", KeyCode.ENTER, KeyCode.ENTER, KeyCode.TAB, KeyCode.ENTER)
        asyncio.run(screen.run_job(key="mutate"))
        assert not screen.state.model.snapshot.conflicts
        screen.press("C", KeyCode.TAB, KeyCode.ENTER)
        asyncio.run(screen.run_job(key="mutate"))
        assert not queries.read(series).rebase
        assert cli.git(series, "log", "--format=%s") == b"second\ndependent\nfirst\nbase\n"
        assert (series / "draft notes.md").read_bytes() == b"note\n"
