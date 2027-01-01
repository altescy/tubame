import os
import subprocess
from pathlib import Path

import pytest

pytest_plugins = ["tests.emulator"]


def run(folder: Path, *args: str, env: dict[str, str] | None = None) -> None:
    subprocess.run(
        ["git", *args],
        cwd=folder,
        check=True,
        capture_output=True,
        env={**os.environ, **env} if env else None,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """One commit of history, one modified file and one untracked file.

    The base commit carries a fixed date so newer branches always sort first.
    """
    run(tmp_path, "init", "-q", "-b", "main")
    run(tmp_path, "config", "user.email", "tubame@example.com")
    run(tmp_path, "config", "user.name", "Tubame")
    (tmp_path / "hello.txt").write_text("original\n")
    run(tmp_path, "add", ".")
    run(tmp_path, "commit", "-q", "-m", "base", env={"GIT_COMMITTER_DATE": "2020-01-01 00:00:00"})
    (tmp_path / "hello.txt").write_text("revised\n")
    (tmp_path / "draft notes.md").write_text("note\n")
    return tmp_path


@pytest.fixture
def origin(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Keep the remote HEAD aligned with the test branch regardless of init.defaultBranch."""
    bare = tmp_path_factory.mktemp("remote") / "origin.git"
    run(repo, "init", "-q", "--bare", "-b", "main", str(bare))
    run(repo, "remote", "add", "origin", str(bare))
    return bare


def push_peer_change(origin: Path) -> None:
    """Advance the same branch as the first push from a second checkout."""
    peer = origin.parent / "peer"
    run(origin.parent, "clone", "-q", str(origin), str(peer))
    assert (peer / "hello.txt").read_text() == "original\n"
    run(peer, "config", "user.email", "peer@example.com")
    run(peer, "config", "user.name", "Peer")
    (peer / "peer.txt").write_text("peer\n")
    run(peer, "add", "peer.txt")
    run(peer, "commit", "-q", "-m", "peer work")
    run(peer, "push", "-q")
