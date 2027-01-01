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
