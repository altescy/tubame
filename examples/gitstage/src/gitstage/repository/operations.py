"""Commit, move refs, manage stashes and communicate with remotes."""

from pathlib import Path

from .cli import display, git
from .queries import checked_ref, rebase_state
from .records import Branch, Stash
from .working_tree import require_merged


def resume_rebase(folder: Path, expected: str, *, abort: bool) -> str:
    """Run only the operation that was reviewed in the confirmation dialog."""
    if rebase_state(folder) != expected:
        raise OSError("Rebase changed; press r to reload")
    if not abort:
        require_merged(folder)
    try:
        git(folder, "rebase", "--abort" if abort else "--continue", env={"GIT_EDITOR": "true"})
    except OSError:
        if rebase_state(folder) not in (None, expected):
            return "Rebase paused again · C continue or A abort"
        raise
    return "Aborted rebase" if abort else "Continued rebase"


def commit(folder: Path, message: str) -> str:
    """Create one commit from the index and report its summary line."""
    return display(git(folder, "commit", "-m", message).split(b"\n")[0])


def checkout(folder: Path, branch: Branch) -> None:
    """Move HEAD and the working tree to one branch."""
    git(folder, "checkout", branch.name)


def create_branch(folder: Path, name: str) -> None:
    """Create one branch at HEAD and check it out."""
    git(folder, "checkout", "-b", name)


def branch_at(folder: Path, name: str, sha: str) -> None:
    """Create a branch at a log entry without changing HEAD, index or working files."""
    git(folder, "branch", "--", name, sha)


def delete_branch(folder: Path, branch: Branch) -> None:
    """Delete one merged branch, keeping its commits reachable."""
    git(folder, "branch", "-d", branch.name)


def soft_reset(folder: Path, sha: str) -> None:
    """Move HEAD back to one commit, keeping the index and the working tree."""
    git(folder, "reset", "--soft", sha)


def remotes(folder: Path) -> tuple[str, ...]:
    """The configured remotes, in Git's own order."""
    return tuple(display(line) for line in git(folder, "remote").removesuffix(b"\n").split(b"\n") if line)


def fetch(folder: Path) -> None:
    """Update every remote's tracking branches, failing when none is configured."""
    if not remotes(folder):
        raise OSError("No remote is configured; add one first")
    git(folder, "fetch", "--all")


def pull(folder: Path) -> None:
    """Fast-forward the current branch to its upstream."""
    git(folder, "pull", "--ff-only")


def push(folder: Path, branch: Branch) -> None:
    """Publish one branch, creating its upstream when it has none."""
    if branch.upstream:
        git(folder, "push")
        return
    known = remotes(folder)
    if not known:
        raise OSError("No remote is configured; add one first")
    git(folder, "push", "--set-upstream", known[0], branch.name)


def push_stash(folder: Path, message: str) -> None:
    """Stash every change, including untracked files, under one name."""
    git(folder, "stash", "push", "--include-untracked", "-m", message)


def pop_stash(folder: Path, stash: Stash) -> None:
    """Apply one stash and remove it when the apply is clean."""
    git(folder, "stash", "pop", checked_ref(folder, stash))


def drop_stash(folder: Path, stash: Stash) -> None:
    """Remove one stash entry without applying it."""
    git(folder, "stash", "drop", checked_ref(folder, stash))
