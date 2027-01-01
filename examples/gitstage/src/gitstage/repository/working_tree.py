"""Validate and apply changes to working files and the index."""

import os
import stat
import tempfile
from pathlib import Path

from .cli import git
from .conflicts import Choice, Conflict
from .patches import Patch
from .previews import conflict_preview, diff
from .queries import read, unmerged
from .records import STAGED, Entry, Snapshot


def require_merged(folder: Path, *paths: bytes) -> None:
    """A bulk or stale command must never accept conflict markers as a resolution."""
    if unmerged(folder, *paths):
        raise OSError("Resolve conflicts individually first; press r to reload")


def resolve_blocks(folder: Path, entry: Entry, reviewed: Conflict, choices: tuple[Choice, ...]) -> None:
    """Prepare the result beside the target, then recheck before replacing it."""
    path = folder / os.fsdecode(entry.raw)
    content = reviewed.result(choices)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise OSError("Resolve links outside Gitstage")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.close()
            temporary.chmod(stat.S_IMODE(info.st_mode))
            if conflict_preview(folder, entry).conflict != reviewed:
                raise OSError("Conflict changed; press r to reload")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    try:
        mark_resolved(folder, entry, Conflict(reviewed.stages, content, reviewed.marker_size))
    except OSError as error:
        raise OSError(f"Resolution saved but not staged; reload: {error}") from error


def mark_resolved(folder: Path, entry: Entry, reviewed: Conflict) -> None:
    """Stage the reviewed file only if neither side changed since the preview."""
    if reviewed.has_markers or conflict_preview(folder, entry).conflict != reviewed:
        raise OSError("Conflict changed or markers remain; press r to reload")
    git(folder, "--literal-pathspecs", "add", "--", entry.raw)


def apply_hunk(folder: Path, entry: Entry, preview: Patch, index: int, selected: range | None = None) -> None:
    """Apply only the reviewed bytes to the index, rejecting stale previews."""
    if diff(folder, entry).patch != preview:
        raise OSError("Change is out of date; press r to reload")
    reverse = entry.section == STAGED
    options = ["--cached", "--whitespace=nowarn"]
    if reverse:
        options.append("--reverse")
    if selected is not None:
        options.append("--recount")
    data = preview.select(index, selected, reverse=reverse)
    git(folder, "apply", *options, data=data)


def stage(folder: Path, entry: Entry) -> None:
    """Copy one working-tree change into the index."""
    require_merged(folder, entry.raw)
    git(folder, "--literal-pathspecs", "add", "--", entry.raw)


def unstage(folder: Path, entry: Entry) -> None:
    """Return one index change to the working-tree side."""
    require_merged(folder, entry.raw)
    git(folder, "--literal-pathspecs", "reset", "--", entry.raw)


def directory_changes(snapshot: Snapshot, directory: bytes) -> tuple[Entry, ...]:
    return tuple(e for e in (*snapshot.unstaged, *snapshot.untracked) if e.raw.startswith(directory + b"/"))


def stage_directory(folder: Path, directory: bytes, expected: tuple[Entry, ...]) -> None:
    """Pass the reviewed names literally; a directory pathspec could scoop up new files."""
    fresh = read(folder)
    if fresh.conflicts or not expected or directory_changes(fresh, directory) != expected:
        raise OSError("Directory contents changed; reload before staging")
    data = b"".join(entry.raw + b"\0" for entry in expected)
    git(folder, "--literal-pathspecs", "add", "--pathspec-from-file=-", "--pathspec-file-nul", data=data)


def stage_all(folder: Path) -> None:
    """Copy every change, tracked or new, into the index."""
    require_merged(folder)
    git(folder, "add", "-A")


def unstage_all(folder: Path) -> None:
    """Empty the index without touching any working-tree file."""
    require_merged(folder)
    git(folder, "reset")
