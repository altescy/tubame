"""Drive the staging surface through public transitions without a terminal."""

import asyncio
import subprocess
from pathlib import Path

import pytest
from tubame.core import Done, KeyCode, Mouse, MouseButton, Size, Theme

from gitstage.main import application, load
from gitstage.messages import Loaded, PreviewFailed, Shown
from gitstage.repository import cli, queries, records
from tests.conftest import run
from tests.support import open_screen


def test_navigation_and_sections(repo: Path) -> None:
    screen = open_screen(repo)
    screen.expect_focus("status", "unstaged:hello.txt")
    screen.press(KeyCode.DOWN)
    screen.expect_focus("status", "untracked:draft notes.md")
    screen.press("k")
    screen.expect_focus("status", "unstaged:hello.txt")
    screen.complete(
        Shown(records.UNSTAGED, "hello.txt", records.Diff(records.UNSTAGED, "hello.txt", ("-original", "+revised"))),
        key="diff",
    )
    screen.press(" ")
    assert screen.jobs == (((), "mutate"),)
    run(repo, "add", "hello.txt")
    screen.complete(Loaded(queries.read(repo), ((records.STAGED, "hello.txt"),), "Staged hello.txt"), key="mutate")
    screen.expect_focus("status", "staged:hello.txt")
    screen.expect_text("Staged hello.txt")
    screen.press(KeyCode.DOWN)
    screen.expect_focus("status", "untracked:draft notes.md")


def test_toggle_runs_real_git(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.pick == (records.STAGED, "hello.txt")
    assert model.status == "Staged hello.txt"
    assert [entry.path for entry in model.snapshot.staged] == ["hello.txt"]
    assert [entry.path for entry in model.snapshot.untracked] == ["draft notes.md"]
    assert not model.snapshot.unstaged and not model.busy


def test_stage_everything(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("a")
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.status == "Staged everything"
    assert len(model.snapshot.staged) == 2
    assert model.pick == (records.STAGED, "hello.txt")
    assert not model.snapshot.unstaged and not model.snapshot.untracked


def test_unstage_keeps_the_modified_file(repo: Path) -> None:
    run(repo, "add", "hello.txt")
    screen = open_screen(repo)
    screen.expect_focus("status", "staged:hello.txt")
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.pick == (records.UNSTAGED, "hello.txt")
    assert not model.snapshot.staged
    assert model.status == "Unstaged hello.txt"


def test_unstage_returns_new_files_to_untracked(repo: Path) -> None:
    run(repo, "add", "draft notes.md")
    screen = open_screen(repo)
    screen.press("j")
    screen.expect_focus("status", "staged:draft notes.md")
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.pick == (records.UNTRACKED, "draft notes.md")
    assert [entry.path for entry in model.snapshot.untracked] == ["draft notes.md"]


def test_tab_scrolls_the_change(repo: Path) -> None:
    (repo / "hello.txt").write_text("".join(f"line {i}\n" for i in range(120)))
    screen = open_screen(repo)
    start = screen.state
    screen.press(KeyCode.TAB)
    assert screen.state.model.panel == "main"
    for _ in range(5):
        screen.press("j")
    screen.expect_text("+line 17")
    assert screen.state.model.pick == start.model.pick and screen.state.model.panel == "main"
    screen.press(KeyCode.TAB)
    assert screen.state.model.panel == "side"


def test_selection_replaces_the_pending_diff(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("j")
    assert screen.jobs == (((), "diff"),)
    screen.press("k")
    stale = Shown(records.UNTRACKED, "draft notes.md", records.Diff(records.UNTRACKED, "draft notes.md", ("+note",)))
    screen.complete(stale, key="diff")
    assert screen.state.model.diff is None  # the newer selection discarded the old result
    screen.press("j")
    fresh = Shown(records.UNTRACKED, "draft notes.md", records.Diff(records.UNTRACKED, "draft notes.md", ("+note",)))
    screen.complete(fresh, key="diff")
    screen.expect_text("+note")


def test_click_selects_the_row(repo: Path) -> None:
    screen = open_screen(repo)
    row = next(i for i, line in enumerate(screen.lines) if "draft notes.md" in line)
    screen.click(2, row)
    screen.expect_focus("status", "untracked:draft notes.md")
    assert screen.state.model.pick == (records.UNTRACKED, "draft notes.md")


def test_wheel_scrolls_only_the_change(repo: Path) -> None:
    (repo / "hello.txt").write_text("".join(f"line {i}\n" for i in range(120)))
    screen = open_screen(repo)
    start = screen.state
    for _ in range(5):
        screen.mouse(Mouse(60, 8, MouseButton.WHEEL_DOWN))
    screen.expect_text("+line 15")
    assert screen.state.model == start.model and screen.state.focus == start.focus


def make_topic(repo: Path) -> None:
    """One extra branch whose tip is newer than anything on main."""
    run(repo, "checkout", "-q", "-b", "topic")
    (repo / "topic.txt").write_text("t\n")
    run(repo, "add", "topic.txt")
    run(repo, "commit", "-q", "-m", "topic work")
    run(repo, "checkout", "-q", "main")


def test_search_keeps_focus_and_defers_git_until_enter(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("/", "D", "r", "a", "f", "t", " ")
    screen.expect_focus("find", "query")
    screen.expect_text("draft notes.md")
    assert not screen.jobs
    screen.press(KeyCode.ENTER)
    screen.expect_focus("status", "untracked:draft notes.md")
    assert screen.jobs == (((), "diff"),)
    asyncio.run(screen.run_job(key="diff"))
    screen.expect_text("+note")


def test_search_arrows_and_cancel(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("/", KeyCode.DOWN)
    screen.expect_text("2/2")
    screen.press(KeyCode.ENTER)
    screen.expect_focus("status", "untracked:draft notes.md")
    screen.press("/", "z", "z", KeyCode.ENTER)
    screen.expect_text("No matches")
    screen.press(KeyCode.ESCAPE)
    screen.expect_focus("status", "untracked:draft notes.md")


def test_search_commit_subject_and_opened_file(repo: Path) -> None:
    run(repo, "commit", "-am", "latest")
    screen = open_screen(repo)
    screen.press("3", "/", "b", "a", "s", "e", KeyCode.ENTER)
    sha = screen.state.model.snapshot.commits[1].sha
    screen.expect_focus("commits", sha)
    screen.press(KeyCode.ENTER)
    asyncio.run(screen.run_job(key="files"))
    screen.press("/", "h", "e", "l", KeyCode.ENTER)
    assert screen.state.model.pick == ("file", f"{sha}:hello.txt")


def test_tabs_remember_their_selections(repo: Path) -> None:
    make_topic(repo)
    screen = open_screen(repo)
    screen.press("2")
    screen.expect_focus("branches", "topic")
    screen.press("j")
    screen.expect_focus("branches", "main")
    screen.press("1")
    screen.expect_focus("status", "unstaged:hello.txt")
    screen.press("2")
    screen.expect_focus("branches", "main")
    screen.press("3")
    assert screen.state.model.pick is not None
    screen.expect_focus("commits", screen.state.model.pick[1])
    screen.press("4")
    screen.expect_text("No stashes")
    screen.press("c")
    assert screen.state.model.sheet is None  # keys only apply on their own tab


def test_checkout_switches_branch(repo: Path) -> None:
    make_topic(repo)
    screen = open_screen(repo)
    screen.press("2")
    screen.expect_focus("branches", "topic")
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.status == "Checked out topic"
    assert model.pick == ("branch", "topic")
    topic = model.snapshot.branch_of("topic")
    assert topic is not None and topic.current
    screen.press("1")
    screen.expect_focus("status", "unstaged:hello.txt")


def test_checkout_of_the_current_branch(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("2")
    screen.press("j")
    screen.expect_focus("branches", "main")
    screen.complete(Shown("branch", "main", records.Diff("branch", "main", ("(base)",))), key="diff")
    screen.press(" ")
    screen.expect_text("Already on main")
    assert not screen.jobs


def test_new_branch_sheet(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("2")
    screen.press("n")
    screen.expect_focus("create", "name")
    screen.press("f", "e", "a", "t", "u", "r", "e")
    screen.press(KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.status == "Created feature"
    assert model.sheet is None
    feature = model.snapshot.branch_of("feature")
    assert feature is not None and feature.current
    assert model.pick == ("branch", "feature")


def test_new_branch_requires_a_name(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("2")
    screen.complete(Shown("branch", "main", records.Diff("branch", "main", ("(base)",))), key="diff")
    screen.press("n")
    screen.press(KeyCode.ENTER)
    screen.expect_focus("create", "name")
    assert screen.state.model.status == "Write a branch name first"
    assert not screen.jobs


def test_delete_branch_confirms_first(repo: Path) -> None:
    run(repo, "branch", "quick")  # at main's tip, so a safe delete succeeds
    screen = open_screen(repo)
    screen.press("2")
    screen.press("j")
    screen.expect_focus("branches", "quick")
    screen.complete(Shown("branch", "quick", records.Diff("branch", "quick", ("(base)",))), key="diff")
    screen.press("d")
    screen.expect_text("Delete branch quick?")
    screen.press(KeyCode.ESCAPE)
    assert screen.state.model.confirm is None and not screen.jobs
    screen.press("d")
    screen.expect_text("Delete branch quick?")
    screen.press(KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.status == "Deleted quick"
    assert model.snapshot.branch_of("quick") is None


def test_commits_show_their_change(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("3")
    pick = screen.state.model.pick
    assert pick is not None and pick[0] == "commit"
    assert screen.jobs == (((), "diff"),)
    asyncio.run(screen.run_job(key="diff"))
    model = screen.state.model
    assert model.diff is not None
    assert model.diff.lines[0].startswith("commit ")
    screen.expect_text("+original")


def test_open_commit_files(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("3")
    pick = screen.state.model.pick
    assert pick is not None and pick[0] == "commit"
    sha = pick[1]
    screen.press(KeyCode.ENTER)
    assert ((), "files") in screen.jobs
    asyncio.run(screen.run_job(key="files"))
    model = screen.state.model
    assert model.opened == sha
    assert [file.path for file in (model.files or ())] == ["hello.txt"]
    assert model.pick == ("file", f"{sha}:hello.txt")
    asyncio.run(screen.run_job(key="diff"))
    screen.expect_text("+original")
    screen.press(KeyCode.ESCAPE)
    model = screen.state.model
    assert model.opened is None and model.files is None
    assert model.pick == ("commit", sha)


def test_commit_files_navigation(repo: Path) -> None:
    (repo / "extra.txt").write_text("x\n")
    run(repo, "add", ".")
    run(repo, "commit", "-q", "-m", "second")
    screen = open_screen(repo)
    screen.press("3")
    screen.press(KeyCode.ENTER)
    asyncio.run(screen.run_job(key="files"))
    model = screen.state.model
    assert [(file.status, file.path) for file in (model.files or ())] == [
        ("A", "draft notes.md"),
        ("A", "extra.txt"),
        ("M", "hello.txt"),
    ]
    first = screen.state.model.pick
    assert first is not None and first[1].endswith("draft notes.md")
    screen.press("j")
    second = screen.state.model.pick
    assert second is not None and second[1].endswith("extra.txt")
    screen.expect_focus("commits", second[1])
    asyncio.run(screen.run_job(key="diff"))
    screen.expect_text("+x")


def test_create_stash_from_sheet(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("4")
    screen.expect_text("No stashes")
    screen.press("n")
    screen.expect_focus("stash", "name")
    screen.press("w", "i", "p")
    screen.press(KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.status == "Stashed wip"
    assert model.pick == ("stash", "0")
    assert [stash.message for stash in model.snapshot.stashes] == ["On main: wip"]
    assert not model.snapshot.unstaged and not model.snapshot.untracked


def test_stash_name_required(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("4")
    screen.press("n")
    screen.press(KeyCode.ENTER)
    screen.expect_focus("stash", "name")
    assert screen.state.model.status == "Write a stash name first"
    assert not screen.jobs


def test_soft_reset_after_confirmation(repo: Path) -> None:
    run(repo, "commit", "-q", "--allow-empty", "-m", "second")
    screen = open_screen(repo)
    screen.press("3")
    screen.press("j")
    pick = screen.state.model.pick
    assert pick is not None and pick[0] == "commit"
    screen.press(" ")
    screen.expect_text(f"Soft reset to {pick[1]}?")
    screen.press(KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.status == f"Reset to {pick[1]}"
    assert model.confirm is None
    subject = subprocess.run(["git", "log", "-1", "--format=%s"], cwd=repo, capture_output=True, text=True, check=True)
    assert subject.stdout.strip() == "base"


def test_stash_pop_returns_the_change(repo: Path) -> None:
    run(repo, "stash", "push", "-q", "-m", "wip revision")
    screen = open_screen(repo)
    screen.press("4")
    screen.expect_focus("stash", "0")
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.status == "Popped stash@{0}"
    assert not model.snapshot.stashes
    assert [entry.path for entry in model.snapshot.unstaged] == ["hello.txt"]


def test_stash_drop_after_confirmation(repo: Path) -> None:
    run(repo, "stash", "push", "-q", "-m", "wip revision")
    (repo / "hello.txt").write_text("kept\n")
    screen = open_screen(repo)
    screen.press("4")
    screen.expect_focus("stash", "0")
    screen.press("d")
    screen.expect_text("Drop stash@{0}?")
    screen.press(KeyCode.TAB, KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.status == "Dropped stash@{0}"
    assert not model.snapshot.stashes
    assert [entry.path for entry in model.snapshot.unstaged] == ["hello.txt"]
    assert (repo / "hello.txt").read_text() == "kept\n"


def test_commit_from_the_dialog(repo: Path) -> None:
    run(repo, "add", ".")
    screen = open_screen(repo, rows=24)
    screen.press("c")
    screen.expect_focus("commit", "summary")
    screen.press("F", "i", "r", "s", "t")
    screen.expect_text("First")
    screen.press(KeyCode.ENTER)
    assert screen.jobs == (((), "mutate"),)
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.sheet is None
    assert model.status.startswith("[main ")
    subject = subprocess.run(["git", "log", "-1", "--format=%s"], cwd=repo, capture_output=True, text=True, check=True)
    assert subject.stdout.strip() == "First"
    assert not model.snapshot.staged


def test_commit_with_description(repo: Path) -> None:
    run(repo, "add", ".")
    screen = open_screen(repo, rows=24)
    screen.press("c")
    screen.press("O", "n", "e")
    screen.press(KeyCode.TAB)
    screen.expect_focus("commit", "description")
    screen.press("T", "w", "o")
    screen.press(KeyCode.TAB)
    screen.expect_focus("commit", "confirm")
    screen.press(KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    body = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=repo, capture_output=True, text=True, check=True)
    assert body.stdout.splitlines()[0] == "One"
    assert body.stdout.splitlines()[2] == "Two"


def test_commit_failure_restores_both_fields(repo: Path) -> None:
    run(repo, "add", "hello.txt")
    screen = open_screen(repo, rows=24)
    screen.press("c", "O", "n", "e", KeyCode.TAB, "T", "w", "o", KeyCode.TAB)
    # A separate Git client empties the index before submission.
    run(repo, "reset", "-q")
    screen.press(KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    screen.expect_focus("commit", "summary")
    screen.expect_text("One")
    screen.expect_text("Two")
    assert not screen.state.model.busy
    run(repo, "add", "hello.txt")
    screen.press(KeyCode.ENTER)
    asyncio.run(screen.run_job(key="mutate"))
    assert screen.state.model.sheet is None
    assert cli.git(repo, "log", "-1", "--format=%B").strip() == b"One\n\nTwo"


def test_failed_preview_cannot_unlock_a_write(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("j", " ")
    screen.complete(PreviewFailed("failed", pick=(records.UNTRACKED, "draft notes.md")), key="diff")
    assert screen.state.model.busy
    screen.press("2", " ")
    assert screen.state.model.tab == "files"
    asyncio.run(screen.run_job(key="mutate"))
    assert screen.state.model.pick == (records.STAGED, "draft notes.md")


def test_commit_requires_a_summary(repo: Path) -> None:
    run(repo, "add", ".")
    screen = open_screen(repo, rows=24)
    screen.press("c")
    screen.press(KeyCode.ENTER)
    screen.expect_focus("commit", "summary")
    assert screen.state.model.status == "Write a summary first"
    assert not screen.jobs


def test_commit_needs_staged_changes(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("c")
    screen.expect_text("Nothing staged to commit")
    assert screen.state.model.sheet is None


def test_push_fetch_and_pull(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    bare = tmp_path_factory.mktemp("bare") / "remote.git"
    run(repo, "init", "-q", "--bare", str(bare))
    run(repo, "remote", "add", "origin", str(bare))
    screen = open_screen(repo)
    screen.press("P")
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.pick == (records.UNSTAGED, "hello.txt")
    assert model.status == "Pushed main to a new upstream"
    assert model.snapshot.upstream == "origin/main"

    peer = tmp_path_factory.mktemp("peer") / "work"
    run(peer.parent, "clone", "-q", str(bare), "work")
    run(peer, "config", "user.email", "peer@example.com")
    run(peer, "config", "user.name", "Peer")
    (peer / "peer.txt").write_text("peer\n")
    run(peer, "add", ".")
    run(peer, "commit", "-q", "-m", "peer work")
    run(peer, "push", "-q")

    screen.press("f")
    asyncio.run(screen.run_job(key="mutate"))
    assert screen.state.model.status == "Fetched"
    assert screen.state.model.snapshot.behind == 1
    screen.press("p")
    asyncio.run(screen.run_job(key="mutate"))
    model = screen.state.model
    assert model.status == "Pulled into main"
    assert model.snapshot.behind == 0
    assert model.snapshot.commits[0].subject == "peer work"


def test_pull_without_an_upstream(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("p")
    screen.expect_text("The branch has no upstream to pull")
    assert not screen.jobs


def test_refresh_after_an_external_edit(repo: Path) -> None:
    screen = open_screen(repo)
    (repo / "extra.txt").write_text("new\n")
    screen.press("r")
    assert screen.jobs == (((), "refresh"),)
    screen.complete(Loaded(queries.read(repo), (), "Reloaded"), key="refresh")
    model = screen.state.model
    assert model.status == "Reloaded"
    assert "extra.txt" in [entry.path for entry in model.snapshot.untracked]


def test_help_overlay(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press("?")
    screen.expect_text("Keybindings")
    screen.press(KeyCode.PAGE_DOWN)
    screen.expect_text("Fetch, pull, push")
    screen.press(KeyCode.PAGE_UP)
    screen.expect_text("Files, Branches, Commits")
    screen.press(KeyCode.ESCAPE)
    assert screen.state.model.modal is None


def test_workspace_adapts_to_terminal_and_focus(repo: Path) -> None:
    screen = open_screen(repo, columns=110, rows=24)
    for title in ("Status", "[1] Files", "[2] Branches", "[3] Commits", "[4] Stash", "Unstaged changes"):
        screen.expect_text(title)
    assert "stage/unstage" in screen.lines[-1]
    screen.press("l")
    screen.expect_focus("branches", "main")
    assert "checkout" in screen.lines[-1]
    screen.press(KeyCode.LEFT)
    asyncio.run(screen.run_job(key="diff"))
    screen.resize(56, 11)
    screen.expect_text("hello.txt")
    assert "[2] Branches" not in "\n".join(screen.lines)
    screen.press(KeyCode.TAB)
    screen.expect_text("+revised")
    assert "[1] Files" not in "\n".join(screen.lines)
    screen.resize(80, 24)
    screen.expect_text("[1] Files")
    screen.press("z")
    screen.expect_text("Unstaged changes")
    assert "[1] Files" not in "\n".join(screen.lines)
    screen.press(KeyCode.ESCAPE, KeyCode.ESCAPE)
    screen.expect_text("[1] Files")
    screen.expect_focus("status", "unstaged:hello.txt")


def test_click_an_inactive_panel_and_cycle(repo: Path) -> None:
    screen = open_screen(repo)
    row = next(i for i, line in enumerate(screen.lines) if "✓ main" in line)
    screen.click(4, row)
    screen.expect_focus("branches", "main")
    assert screen.state.model.tab == "branches"
    screen.press(" ")
    screen.expect_text("Already on main")
    assert not queries.read(repo).staged
    screen.press("l", "l", "l")
    screen.expect_focus("status", "unstaged:hello.txt")
    screen.press("h")
    assert screen.state.model.tab == "stash"


def test_partial_path_shows_both_sides_and_can_swap(repo: Path) -> None:
    run(repo, "add", "hello.txt")
    (repo / "hello.txt").write_text("future\n")
    screen = open_screen(repo)
    screen.expect_text("Staged changes")
    screen.expect_text("Unstaged changes")
    screen.expect_text("+future")
    screen.expect_text("+revised")
    assert screen.state.model.snapshot.changed_count == 2
    screen.press("s")
    screen.expect_focus("status", "staged:hello.txt")
    asyncio.run(screen.run_job(key="diff"))
    assert "Staged changes" in screen.lines[0]
    screen.press(KeyCode.ENTER)
    screen.expect_text("Space unstage")
    assert "+future" not in "\n".join(screen.lines)


def test_commit_preview_marks_file_boundaries(repo: Path) -> None:
    run(repo, "add", ".")
    run(repo, "commit", "-qm", "two files")
    screen = open_screen(repo, columns=110, rows=32)
    screen.press("3")
    asyncio.run(screen.run_job(key="diff"))
    screen.expect_text("diff --git a/draft notes.md b/draft notes.md")
    screen.expect_text("diff --git a/hello.txt b/hello.txt")
    screen.expect_text("+2 -1")


def test_graph_connectors_are_not_selectable(repo: Path) -> None:
    make_topic(repo)
    run(repo, "commit", "-am", "main work")
    run(repo, "merge", "--no-ff", "-m", "join", "topic")
    screen = open_screen(repo, columns=124, rows=34)
    screen.press("3")
    screen.expect_text("join")
    commits = screen.state.model.snapshot.commits
    assert len(commits) == 4
    assert "╲" in "".join(commits[0].connectors)
    screen.expect_text("╲")
    screen.press("j")
    screen.expect_focus("commits", commits[1].sha)


def test_clean_repository_quits(tmp_path: Path) -> None:
    run(tmp_path, "init", "-q", "-b", "main")
    run(tmp_path, "config", "user.email", "tubame@example.com")
    run(tmp_path, "config", "user.name", "Tubame")
    (tmp_path / "seed.txt").write_text("seed\n")
    run(tmp_path, "add", ".")
    run(tmp_path, "commit", "-q", "-m", "seed")
    app = application(tmp_path, *load(tmp_path), Theme())
    state = app.start()
    lines = state.lines(Size(80, 24))
    assert "Working tree clean" in "\n".join(lines)
    assert state.model.pick is None
    assert isinstance(app.key(state, "q"), Done)
