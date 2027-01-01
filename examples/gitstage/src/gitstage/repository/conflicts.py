"""Inspect a conflicted working file without following links or editing it."""

import os
import stat
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class Choice(StrEnum):
    OURS = "ours"
    THEIRS = "theirs"
    BOTH = "both"


@dataclass(frozen=True, slots=True)
class Block:
    """Line offsets in the original file. The optional base is never included."""

    start: int
    base: int | None
    divider: int
    end: int

    def keep(self, choice: Choice) -> tuple[range, ...]:
        ours = range(self.start + 1, self.base if self.base is not None else self.divider)
        theirs = range(self.divider + 1, self.end)
        if choice == Choice.BOTH:
            return ours, theirs
        return (ours,) if choice == Choice.OURS else (theirs,)


def parse_blocks(rows: list[bytes], markers: frozenset[int], size: int) -> tuple[Block, ...]:
    """Accept complete merge and diff3 groups only. Reject ambiguous input."""
    blocks: list[Block] = []
    start = base = divider = None
    for i in sorted(markers):
        line = rows[i].removesuffix(b"\r")
        token, rest = line[:size], line[size:]
        if rest and not rest.startswith(b" "):
            return ()
        if token.startswith(b"<") and start is None:
            start = i
        elif token.startswith(b"|") and start is not None and base is None and divider is None:
            base = i
        elif token.startswith(b"=") and start is not None and divider is None and not rest:
            divider = i
        elif token.startswith(b">") and start is not None and divider is not None:
            blocks.append(Block(start, base, divider, i))
            start = base = divider = None
        else:
            return ()
    return tuple(blocks) if start is None else ()


@dataclass(frozen=True, slots=True)
class Conflict:
    """Exact working bytes and Git stages shown before marking a path resolved."""

    stages: bytes
    content: bytes
    marker_size: int
    markers: frozenset[int] = field(init=False)
    blocks: tuple[Block, ...] = field(init=False)

    def __post_init__(self) -> None:
        prefixes = tuple(char * self.marker_size for char in (b"<", b">", b"=", b"|"))
        rows = self.content.split(b"\n")
        markers = frozenset(i for i, line in enumerate(rows) if line.startswith(prefixes))
        object.__setattr__(self, "markers", markers)
        object.__setattr__(self, "blocks", parse_blocks(rows, markers, self.marker_size))

    def splice[T](self, rows: Sequence[T], choices: tuple[Choice, ...]) -> tuple[T, ...]:
        """Use the same line ranges for the terminal preview and raw file bytes."""
        if not self.blocks or len(choices) != len(self.blocks):
            raise OSError("Choose a resolution for every block")
        result: list[T] = []
        cursor = 0
        for block, choice in zip(self.blocks, choices, strict=True):
            result.extend(rows[cursor : block.start])
            for keep in block.keep(choice):
                result.extend(rows[keep.start : keep.stop])
            cursor = block.end + 1
        result.extend(rows[cursor:])
        return tuple(result)

    def result(self, choices: tuple[Choice, ...]) -> bytes:
        """Retain original bytes, including CRLF, tabs and missing final newlines."""
        return b"\n".join(self.splice(self.content.split(b"\n"), choices))

    @property
    def has_markers(self) -> bool:
        return bool(self.markers)


def read_text(path: Path, limit: int) -> bytes:
    """Limit resolution to ordinary text files. Preserve CRLF and final newlines."""
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        raise OSError("Resolve links, special files and large conflicts outside Gitstage")
    with open(path, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as stream:
        content = stream.read(limit + 1)
    if len(content) > limit or b"\0" in content:
        raise OSError("Resolve binary and large conflicts outside Gitstage")
    return content
