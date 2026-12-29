"""Read a repository snapshot without writing the index or running external diff tools."""

import hashlib
import os
import re
import stat
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

MAX_NEW = 2 * 1024 * 1024
HUNK = re.compile(rb"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@.*$", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Hunk:
    key: str
    side: str
    path: str
    title: str
    lines: tuple[str, ...]
    old: int = 0
    new: int = 0
    blocked: bool = False

    @property
    def file(self) -> tuple[str, str]:
        return self.side, self.path


@dataclass(frozen=True, slots=True)
class Snapshot:
    branch: str
    hunks: tuple[Hunk, ...]
    staged_only: bool = False
    files: tuple[tuple[int, int], ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Index contiguous file groups once for all views of this snapshot."""
        files: list[tuple[int, int]] = []
        start = 0
        while start < len(self.hunks):
            end = start + 1
            while end < len(self.hunks) and self.hunks[end].file == self.hunks[start].file:
                end += 1
            files.append((start, end))
            start = end
        object.__setattr__(self, "files", tuple(files))


def git(folder: Path, *args: str) -> bytes:
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise OSError("Git did not respond in 30 seconds") from exc
    if result.returncode:
        raise OSError(display(result.stderr.rstrip()) or "Git failed")
    return result.stdout


def display(raw: bytes) -> str:
    text = raw.decode("utf-8", "backslashreplace")
    return text if text.isprintable() else ascii(text)[1:-1]


def source(line: bytes) -> str:
    text = line.decode("utf-8", "backslashreplace").expandtabs(4)
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in text)


def root(folder: Path) -> Path:
    return Path(os.fsdecode(git(folder, "rev-parse", "--show-toplevel").removesuffix(b"\n")))


def fingerprint(*fields: bytes) -> str:
    return hashlib.sha256(b"\0".join(fields)).hexdigest()


def tracked(folder: Path, side: str) -> list[Hunk]:
    # In -z mode the ordered numstat records supply lossless paths, even
    # when a patch header has quoted or ambiguous file names.
    result = git(
        folder,
        "diff",
        *(["--cached"] if side == "Staged" else []),
        "--no-renames",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--no-relative",
        "--output-indicator-new=+",
        "--output-indicator-old=-",
        "--output-indicator-context= ",
        "--submodule=short",
        "--full-index",
        "--unified=3",
        "--numstat",
        "-z",
        "--patch",
        "--",
    )
    if not result:
        return []
    stats, sep, body = result.partition(b"\0\0")
    patches = re.split(rb"^diff --git ", body, flags=re.MULTILINE)[1:]
    records = stats.split(b"\0")
    if not sep or len(records) != len(patches):
        raise OSError("Unexpected Git diff format. Check for unresolved merges.")
    items: list[Hunk] = []
    for record, patch in zip(records, patches, strict=True):
        name = record.split(b"\t", 2)[2]
        path = display(name)
        headers = list(HUNK.finditer(patch))
        if not headers:
            # Includes binary object IDs, permissions and empty-file changes.
            lines = tuple(display(line) for line in patch.split(b"\n")[1:] if line)
            items.append(Hunk(fingerprint(side.encode(), name, patch), side, path, "File change", lines))
            continue
        modes = tuple(line for line in patch[: headers[0].start()].splitlines() if b"mode " in line)
        for i, header in enumerate(headers):
            stop = headers[i + 1].start() if i + 1 < len(headers) else len(patch)
            block = patch[header.start() : stop]
            rows = block.removesuffix(b"\n").split(b"\n")[1:]
            lines = tuple(source(line) for line in rows)
            title = display(header[0])
            if modes:
                title += "  " + ", ".join(map(display, modes))
            items.append(
                Hunk(
                    fingerprint(side.encode(), name, *modes, block),
                    side,
                    path,
                    title,
                    lines,
                    int(header[1]),
                    int(header[2]),
                )
            )
    return items


def untracked(folder: Path, name: bytes) -> Hunk:
    path = folder / os.fsdecode(name)
    info = path.lstat()
    label = display(name)
    if stat.S_ISLNK(info.st_mode):
        content = os.fsencode(os.readlink(path))
        lines = ("+Link to " + display(content),)
    elif not stat.S_ISREG(info.st_mode) or info.st_size > MAX_NEW:
        return Hunk(
            fingerprint(b"skip", name),
            "New",
            label,
            "Not loaded",
            ("Special file or larger than 2 MiB. Review separately.",),
            blocked=True,
        )
    else:
        with open(path, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as stream:
            content = stream.read(MAX_NEW + 1)
        if len(content) > MAX_NEW:
            raise OSError(f"{label} changed while reading; refresh")
        if not content:
            lines = ("Empty file",)
        elif b"\0" in content:
            lines = (f"Binary file, {len(content):,} bytes",)
        else:
            lines = tuple("+" + source(line) for line in content.removesuffix(b"\n").split(b"\n"))
            if not content.endswith(b"\n"):
                lines += ("\\ No newline at end of file",)
    mode = oct(info.st_mode)
    return Hunk(fingerprint(b"new", name, mode.encode(), content), "New", label, f"New file  {mode}", lines, new=1)


def scan(folder: Path, *, staged_only: bool = False) -> Snapshot:
    if git(folder, "ls-files", "--unmerged", "-z"):
        raise OSError("Resolve merge conflicts before reviewing changes")
    branch = display(git(folder, "branch", "--show-current").rstrip()) or "Detached HEAD"
    items = tracked(folder, "Staged")
    if staged_only:
        return Snapshot(branch, tuple(items), True)
    items.extend(tracked(folder, "Working"))
    for name in git(folder, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0"):
        if name:
            items.append(untracked(folder, name))
    return Snapshot(branch, tuple(items))
