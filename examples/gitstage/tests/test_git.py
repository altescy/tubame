"""The Git layer: status parsing, repository listings and index mutations."""

import subprocess
from pathlib import Path

import pytest

from gitstage.repository import operations, previews, queries, records, working_tree
from tests.conftest import run


def test_snapshot_sections(repo: Path) -> None:
    snapshot = queries.read(repo)
    assert snapshot.branch == "main" and snapshot.upstream == ""
    assert [entry.path for entry in snapshot.unstaged] == ["hello.txt"]
    assert [entry.status for entry in snapshot.unstaged] == ["M"]
    assert [entry.path for entry in snapshot.untracked] == ["draft notes.md"]
    assert not snapshot.staged
    run(repo, "add", ".")
    staged = queries.read(repo)
    assert [entry.path for entry in staged.staged] == ["draft notes.md", "hello.txt"]
    assert [entry.status for entry in staged.staged] == ["A", "M"]
    assert not staged.unstaged and not staged.untracked


def test_branches_and_log(repo: Path) -> None:
    run(repo, "checkout", "-q", "-b", "topic")
    (repo / "topic.txt").write_text("t\n")
    run(repo, "add", "topic.txt")
    run(repo, "commit", "-q", "-m", "topic work")
    run(repo, "checkout", "-q", "main")
    snapshot = queries.read(repo)
    assert [branch.name for branch in snapshot.branches] == ["topic", "main"]
    current = [branch.name for branch in snapshot.branches if branch.current]
    assert current == ["main"]
    assert [commit.subject for commit in snapshot.commits] == ["base"]
    patch = previews.patch(repo, "commit", snapshot.commits[0].sha, snapshot.commits[0].sha)
    assert patch.lines[0].startswith("commit ")
    assert "+original" in patch.lines


def test_branch_upstream_counts(repo: Path) -> None:
    bare = repo / "remote.git"
    run(repo, "init", "-q", "--bare", str(bare))
    run(repo, "remote", "add", "origin", str(bare))
    run(repo, "push", "-q", "-u", "origin", "main")
    (repo / "hello.txt").write_text("pushed\n")
    run(repo, "add", ".")
    run(repo, "commit", "-q", "-m", "second")
    snapshot = queries.read(repo)
    assert snapshot.upstream == "origin/main"
    assert snapshot.ahead == 1 and snapshot.behind == 0
    tracked = snapshot.branch_of("main")
    assert tracked is not None and tracked.track == "ahead 1"


def test_unborn_branch(tmp_path: Path) -> None:
    run(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "first.txt").write_text("one\n")
    snapshot = queries.read(tmp_path)
    assert snapshot.branch == "main"
    assert [entry.path for entry in snapshot.untracked] == ["first.txt"]
    assert not snapshot.commits and not snapshot.branches


def test_diff_lines(repo: Path) -> None:
    snapshot = queries.read(repo)
    entry = snapshot.find(records.UNSTAGED, "hello.txt")
    assert entry is not None
    assert previews.diff(repo, entry).lines == ("@@ -1 +1 @@", "-original", "+revised")
    fresh = snapshot.find(records.UNTRACKED, "draft notes.md")
    assert fresh is not None
    assert previews.diff(repo, fresh).lines == ("+note",)
    run(repo, "add", "hello.txt")
    indexed = queries.read(repo).staged[0]
    assert previews.diff(repo, indexed).lines == ("@@ -1 +1 @@", "-original", "+revised")


def test_diff_escapes_control_characters(repo: Path) -> None:
    (repo / "escape").write_bytes(b"\x1b[2J\n")
    entry = queries.read(repo).find(records.UNTRACKED, "escape")
    assert entry is not None
    lines = previews.diff(repo, entry).lines
    assert all("\x1b" not in line for line in lines)
    assert any("\\x1b[2J" in line for line in lines)


def test_untracked_kinds(repo: Path) -> None:
    (repo / "escape").symlink_to("missing")
    (repo / "empty").touch()
    (repo / "data").write_bytes(b"\x00")
    (repo / "large").write_bytes(b"x" * (previews.MAX_NEW + 1))
    changes = {entry.path: entry for entry in queries.read(repo).untracked}
    assert changes["escape"].status == "?"
    assert previews.diff(repo, changes["escape"]).lines == ("+Link to missing",)
    assert previews.diff(repo, changes["empty"]).lines == ("+Empty file",)
    assert "Binary" in previews.diff(repo, changes["data"]).lines[0]
    assert previews.diff(repo, changes["large"]).lines[0].startswith("Special file")


def test_stage_unstage_and_commit(repo: Path) -> None:
    snapshot = queries.read(repo)
    entry = snapshot.find(records.UNSTAGED, "hello.txt")
    assert entry is not None
    working_tree.stage(repo, entry)
    assert [e.path for e in queries.read(repo).staged] == ["hello.txt"]
    working_tree.unstage(repo, queries.read(repo).staged[0])
    assert not queries.read(repo).staged
    working_tree.stage_all(repo)
    fresh = queries.read(repo)
    assert len(fresh.staged) == 2 and not fresh.unstaged and not fresh.untracked
    working_tree.unstage_all(repo)
    fresh = queries.read(repo)
    assert not fresh.staged and [e.path for e in fresh.unstaged] == ["hello.txt"]
    assert [e.path for e in fresh.untracked] == ["draft notes.md"]
    entry = queries.read(repo).find(records.UNSTAGED, "hello.txt")
    assert entry is not None
    working_tree.stage(repo, entry)
    summary = operations.commit(repo, "Second")
    assert summary.startswith("[main ")
    subject = subprocess.run(["git", "log", "-1", "--format=%s"], cwd=repo, capture_output=True, text=True, check=True)
    assert subject.stdout.strip() == "Second"


def test_stash_entries_and_patches(repo: Path) -> None:
    run(repo, "stash", "push", "-q", "-m", "first wip")
    (repo / "hello.txt").write_text("other\n")
    run(repo, "stash", "push", "-q", "-m", "second wip")
    snapshot = queries.read(repo)
    assert [(stash.index, stash.message) for stash in snapshot.stashes] == [
        (0, "On main: second wip"),
        (1, "On main: first wip"),
    ]
    lines = previews.stash_patch(repo, snapshot.stashes[0]).lines
    assert "+other" in lines and "-original" in lines
    lines = previews.stash_patch(repo, snapshot.stashes[1]).lines
    assert "+revised" in lines
    operations.pop_stash(repo, snapshot.stashes[1])
    assert [stash.message for stash in queries.read(repo).stashes] == ["On main: second wip"]
    assert (repo / "hello.txt").read_text() == "revised\n"


def test_branch_and_stash_operations(repo: Path) -> None:
    run(repo, "checkout", "-q", "-b", "topic")
    (repo / "topic.txt").write_text("t\n")
    run(repo, "add", "topic.txt")
    run(repo, "commit", "-q", "-m", "topic work")
    run(repo, "checkout", "-q", "main")
    topic = queries.read(repo).branch_of("topic")
    assert topic is not None
    operations.checkout(repo, topic)
    assert queries.read(repo).branch == "topic"
    with pytest.raises(OSError, match="cannot delete"):
        current = queries.read(repo).branch_of("topic")
        assert current is not None
        operations.delete_branch(repo, current)
    main = queries.read(repo).branch_of("main")
    assert main is not None
    operations.delete_branch(repo, main)
    assert [branch.name for branch in queries.read(repo).branches] == ["topic"]
    base = queries.read(repo).commits[-1].sha
    operations.soft_reset(repo, base)
    assert queries.read(repo).commits[0].sha == base
    run(repo, "stash", "push", "-q", "-m", "wip")
    stash = queries.read(repo).stashes[0]
    operations.drop_stash(repo, stash)
    assert not queries.read(repo).stashes


def test_commit_files_and_patches(repo: Path) -> None:
    run(repo, "add", ".")
    run(repo, "commit", "-q", "-m", "second")
    sha = queries.read(repo).commits[0].sha
    files = previews.commit_files(repo, sha)
    assert [(file.status, file.path) for file in files] == [("A", "draft notes.md"), ("M", "hello.txt")]
    patch = previews.file_patch(repo, f"{sha}:hello.txt", sha, files[1])
    assert patch.lines == ("@@ -1 +1 @@", "-original", "+revised")


def test_push_stash(repo: Path) -> None:
    operations.push_stash(repo, "wip work")
    snapshot = queries.read(repo)
    assert snapshot.stashes[0].message == "On main: wip work"
    assert not snapshot.unstaged and not snapshot.untracked


def test_remote_round_trip(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    """A push creates an upstream; a peer's commit arrives by fetch and pull."""
    bare = tmp_path_factory.mktemp("bare") / "remote.git"
    run(repo, "init", "-q", "--bare", str(bare))
    run(repo, "remote", "add", "origin", str(bare))
    current = next(branch for branch in queries.read(repo).branches if branch.current)
    operations.push(repo, current)
    snapshot = queries.read(repo)
    assert snapshot.upstream == "origin/main"
    assert snapshot.ahead == 0 and snapshot.behind == 0

    peer = tmp_path_factory.mktemp("peer") / "work"
    run(peer.parent, "clone", "-q", str(bare), "work")
    run(peer, "config", "user.email", "peer@example.com")
    run(peer, "config", "user.name", "Peer")
    (peer / "peer.txt").write_text("peer\n")
    run(peer, "add", ".")
    run(peer, "commit", "-q", "-m", "peer work")
    run(peer, "push", "-q")

    operations.fetch(repo)
    snapshot = queries.read(repo)
    assert snapshot.behind == 1 and snapshot.ahead == 0
    operations.pull(repo)
    snapshot = queries.read(repo)
    assert snapshot.behind == 0
    assert [commit.subject for commit in snapshot.commits] == ["peer work", "base"]


def test_fetch_and_push_without_a_remote(repo: Path) -> None:
    with pytest.raises(OSError, match="No remote"):
        operations.fetch(repo)
    current = next(branch for branch in queries.read(repo).branches if branch.current)
    with pytest.raises(OSError, match="No remote"):
        operations.push(repo, current)


def test_unusual_paths_round_trip(repo: Path) -> None:
    (repo / "変更 点.txt").write_text("内容\n")
    entry = queries.read(repo).find(records.UNTRACKED, "変更 点.txt")
    assert entry is not None
    assert previews.diff(repo, entry).lines == ("+内容",)
    working_tree.stage(repo, entry)
    assert queries.read(repo).find(records.STAGED, "変更 点.txt") is not None


def test_failed_command_reports_stderr(repo: Path) -> None:
    entry = queries.read(repo).find(records.UNTRACKED, "draft notes.md")
    assert entry is not None
    (repo / "draft notes.md").unlink()
    with pytest.raises(OSError, match="pathspec"):
        working_tree.stage(repo, entry)
