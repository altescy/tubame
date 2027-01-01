"""Read snapshots and verify identities before a write."""

import os
from dataclasses import replace
from pathlib import Path

from .cli import display, git
from .records import STAGED, UNMERGED_CODES, UNSTAGED, UNTRACKED, Branch, Commit, Entry, Snapshot, Stash

GRAPH = str.maketrans({"*": "●", "|": "│", "/": "╱", "\\": "╲", "-": "─"})


def parse_head(record: bytes) -> tuple[str, str, int, int]:
    """Read one porcelain branch header into a name, upstream and counts."""
    body = record[3:]
    if body.startswith(b"No commits yet on "):
        return display(body.removeprefix(b"No commits yet on ")), "", 0, 0
    if body.startswith(b"HEAD (no branch)"):
        return "Detached HEAD", "", 0, 0
    name, linked, rest = body.partition(b"...")
    if not linked:
        name, _, _ = body.partition(b" ")
        return display(name), "", 0, 0
    ahead = behind = 0
    for part in rest.partition(b"[")[2].partition(b"]")[0].split(b", "):
        if part.startswith(b"ahead "):
            ahead = int(part.removeprefix(b"ahead "))
        elif part.startswith(b"behind "):
            behind = int(part.removeprefix(b"behind "))
    return display(name), display(rest.partition(b" [")[0]), ahead, behind


def branches(folder: Path) -> tuple[Branch, ...]:
    """Local branches with their tip commit, newest first."""
    body = git(
        folder,
        "for-each-ref",
        "refs/heads",
        "--sort=-committerdate",
        "--format=%(HEAD)%00%(refname:short)%00%(objectname:short)%00%(upstream:short)"
        "%00%(upstream:track)%00%(committerdate:relative)%00%(contents:subject)",
    )
    items: list[Branch] = []
    for record in body.removesuffix(b"\n").split(b"\n"):
        if not record:
            continue
        head, name, sha, upstream, track, date, subject = (display(part) for part in record.split(b"\x00"))
        items.append(
            Branch(
                name,
                sha,
                head == "*",
                upstream,
                track.removeprefix("[").removesuffix("]"),
                date,
                subject,
            )
        )
    return tuple(items)


def commits(folder: Path, limit: int = 50) -> tuple[Commit, ...]:
    """Let Git place graph lanes; attach connector rows to the preceding commit."""
    body = git(
        folder,
        "log",
        f"-n{limit}",
        "--graph",
        "--no-decorate",
        "--no-color",
        "--no-show-signature",
        "--format=%x00%h%x00%s%x00%cr%x00%H%x00%P",
    )
    items: list[Commit] = []
    for record in body.split(b"\n"):
        if not record:
            continue
        graph, separator, fields = record.partition(b"\0")
        lane = display(graph).translate(GRAPH)
        if not separator:
            if items:
                last = items[-1]
                items[-1] = replace(last, connectors=(*last.connectors, lane))
            continue
        sha, subject, date, oid, parents = (display(part) for part in fields.split(b"\0"))
        items.append(Commit(sha, subject, date, oid, tuple(parents.split()), lane))
    return tuple(items)


def stashes(folder: Path) -> tuple[Stash, ...]:
    """Stash entries with their reflog positions, newest first."""
    body = git(folder, "stash", "list", "--format=%gd%x00%H%x00%s")
    items: list[Stash] = []
    for record in body.removesuffix(b"\n").split(b"\n"):
        if not record:
            continue
        ref, oid, message = record.split(b"\x00", 2)
        items.append(Stash(int(ref.removeprefix(b"stash@{").removesuffix(b"}")), display(message), oid))
    return tuple(items)


def rebase_state(folder: Path) -> str | None:
    """Identify a suspended interactive rebase by its branch, tip, base and progress."""
    directory = folder / os.fsdecode(git(folder, "rev-parse", "--git-path", "rebase-merge").rstrip(b"\n"))
    if not directory.is_dir():
        return None
    try:
        values = tuple((directory / name).read_bytes() for name in ("head-name", "orig-head", "onto", "msgnum"))
    except FileNotFoundError:
        return None
    return display(b"\0".join(values))


def read(folder: Path) -> Snapshot:
    """Read the index sections, the branches, the log and the stashes."""
    staged: list[Entry] = []
    unstaged: list[Entry] = []
    untracked: list[Entry] = []
    head: tuple[str, str, int, int] = "Detached HEAD", "", 0, 0
    head_record = b""
    records = git(folder, "status", "--porcelain=v1", "-b", "-z", "--no-renames", "--untracked-files=all")
    for record in records.split(b"\0"):
        if not record:
            continue
        if record.startswith(b"## "):
            head_record = record
            head = parse_head(record)
            continue
        index, work = chr(record[0]), chr(record[1])
        raw = record[3:]
        path = display(raw)
        if index + work in UNMERGED_CODES:
            unstaged.append(Entry(UNSTAGED, index + work, raw, path))
            continue
        if index not in " ?":
            staged.append(Entry(STAGED, index, raw, path))
        if index == "?":
            untracked.append(Entry(UNTRACKED, "?", raw, path))
        elif work not in " ?":
            unstaged.append(Entry(UNSTAGED, work, raw, path))
    unstaged.sort(key=lambda entry: not entry.conflicted)
    log = () if head_record.startswith(b"## No commits yet") else commits(folder)
    return Snapshot(
        *head,
        tuple(staged),
        tuple(unstaged),
        tuple(untracked),
        branches(folder),
        log,
        stashes(folder),
        rebase_state(folder),
    )


def unmerged(folder: Path, *paths: bytes) -> bytes:
    return git(folder, "--literal-pathspecs", "ls-files", "--unmerged", "-z", "--", *paths)


def checked_ref(folder: Path, stash: Stash) -> str:
    """A stash number can change while the confirmation is open."""
    ref = f"stash@{{{stash.index}}}"
    if git(folder, "rev-parse", "--verify", ref).strip() != stash.oid:
        raise OSError(f"{ref} changed; reload before continuing")
    return ref
