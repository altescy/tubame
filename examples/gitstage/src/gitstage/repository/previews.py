"""Build display rows while retaining original bytes for staging."""

import os
import stat
from dataclasses import replace
from pathlib import Path

from .cli import display, git, source
from .conflicts import Conflict, read_text
from .patches import split_patch
from .queries import checked_ref, unmerged
from .records import STAGED, UNSTAGED, UNTRACKED, Diff, Entry, FileChange, Kind, Snapshot, Stash

MAX_NEW = 2 * 1024 * 1024
HEADERS = (b"diff --git ", b"index ", b"--- ", b"+++ ")


def _patch(kind: Kind, name: str, body: bytes) -> Diff:
    """Remove file metadata without losing source lines such as '+++ title'."""
    lines: list[str] = []
    in_hunk = False
    added = removed = 0
    for line in body.split(b"\n"):
        if line.startswith(b"diff --git "):
            in_hunk = False
            if kind in ("commit", "branch", "stash"):
                lines.append(source(line))
        if line.startswith(b"@@ "):
            in_hunk = True
        if in_hunk:
            if line.startswith(b"+"):
                added += 1
            elif line.startswith(b"-"):
                removed += 1
        if line and (in_hunk or not line.startswith(HEADERS)):
            lines.append(source(line))
    patch = split_patch(body) if kind in (STAGED, UNSTAGED) else None
    return Diff(kind, name, tuple(lines), patch, added=added, removed=removed)


def conflict_preview(folder: Path, entry: Entry) -> Diff:
    """Show the working file, including edits made after the merge."""
    if entry.status not in ("UU", "AA"):
        return Diff(UNSTAGED, entry.path, ("Resolve this conflict outside Gitstage, then press r.",))
    try:
        data = read_text(folder / os.fsdecode(entry.raw), MAX_NEW)
    except OSError as error:
        return Diff(UNSTAGED, entry.path, (display(os.fsencode(str(error))),))
    stages = unmerged(folder, entry.raw)
    if not stages:
        raise OSError("Conflict changed; press r to reload")
    attr = git(folder, "check-attr", "-z", "conflict-marker-size", "--", entry.raw).split(b"\0")[2]
    size = int(attr) if attr.isdigit() and len(attr) <= 8 else 7
    conflict = Conflict(stages, data, size if 0 < size <= MAX_NEW else 7)
    lines = tuple(source(line) for line in data.removesuffix(b"\n").split(b"\n"))
    return Diff(UNSTAGED, entry.path, lines, conflict=conflict)


def preview(folder: Path, snapshot: Snapshot, entry: Entry) -> Diff:
    """Load both sides of a partially staged path in the same preview job."""
    if entry.conflicted:
        return conflict_preview(folder, entry)
    primary = diff(folder, entry)
    if entry.section == UNTRACKED:
        return primary
    other = snapshot.find(UNSTAGED if entry.section == STAGED else STAGED, entry.path)
    return primary if other is None else replace(primary, companion=diff(folder, other))


def diff(folder: Path, entry: Entry) -> Diff:
    """Describe one entry's change without touching the index."""
    if entry.section == UNTRACKED:
        return Diff(UNTRACKED, entry.path, additions(folder, entry.raw))
    cached = ("--cached",) if entry.section == STAGED else ()
    body = git(
        folder,
        "--literal-pathspecs",
        "diff",
        *cached,
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--unified=3",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        "--output-indicator-new=+",
        "--output-indicator-old=-",
        "--output-indicator-context= ",
        "--patch",
        "--",
        entry.raw,
    )
    return _patch(entry.section, entry.path, body)


def patch(folder: Path, kind: Kind, name: str, sha: str) -> Diff:
    """One commit's header, message and change."""
    body = git(folder, "show", "--no-color", "--no-ext-diff", "--no-textconv", "--patch", sha)
    return _patch(kind, name, body)


def stash_patch(folder: Path, stash: Stash) -> Diff:
    """One stash entry's change against the commit it was taken from."""
    return _patch(
        "stash",
        str(stash.index),
        git(
            folder,
            "stash",
            "show",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
            "--patch",
            checked_ref(folder, stash),
        ),
    )


def commit_files(folder: Path, sha: str) -> tuple[FileChange, ...]:
    """The paths one commit touched, with their change kinds."""
    body = git(folder, "show", "--name-status", "--format=", "--no-color", "--no-renames", "-z", sha)
    records = body.split(b"\0")
    items: list[FileChange] = []
    for i in range(0, len(records) - 1, 2):
        status, raw = records[i], records[i + 1]
        if status and raw:
            items.append(FileChange(display(status), raw, display(raw)))
    return tuple(items)


def file_patch(folder: Path, ident: str, sha: str, file: FileChange) -> Diff:
    """One file's change inside one commit."""
    body = git(
        folder,
        "--literal-pathspecs",
        "show",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--patch",
        "--format=",
        sha,
        "--",
        file.raw,
    )
    return _patch("file", ident, body)


def additions(folder: Path, raw: bytes) -> tuple[str, ...]:
    """Present one untracked path as additions without staging it."""
    path = folder / os.fsdecode(raw)
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode):
        return ("+Link to " + display(os.fsencode(os.readlink(path))),)
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_NEW:
        return ("Special file or larger than 2 MiB. Stage it to review.",)
    with open(path, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as stream:
        content = stream.read(MAX_NEW + 1)
    if len(content) > MAX_NEW:
        raise OSError(f"{display(raw)} changed while reading; reload")
    if not content:
        return ("+Empty file",)
    if b"\0" in content:
        return (f"Binary file, {len(content):,} bytes",)
    lines = tuple("+" + source(line) for line in content.removesuffix(b"\n").split(b"\n"))
    if not content.endswith(b"\n"):
        return (*lines, "\\ No newline at end of file")
    return lines
