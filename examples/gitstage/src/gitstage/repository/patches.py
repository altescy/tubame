"""Keep byte-exact Git patches separate from terminal-safe display text."""

import re
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Patch:
    """A single modified file with independently applicable unified hunks."""

    header: bytes
    hunks: tuple[bytes, ...]

    rows: tuple[range, ...] = field(init=False)

    def __post_init__(self) -> None:
        """Compute display ranges once on the Git worker, never during a redraw."""
        rows: list[range] = []
        start = 0
        for hunk in self.hunks:
            end = start + hunk.count(b"\n")
            rows.append(range(start, end))
            start = end
        object.__setattr__(self, "rows", tuple(rows))

    def select(self, index: int, selected: range | None = None, *, reverse: bool = False) -> bytes:
        hunk = self.hunks[index]
        if selected is not None:
            hunk = selected_lines(hunk, selected, reverse=reverse)
        return self.header + hunk


def selected_lines(hunk: bytes, selected: range, *, reverse: bool) -> bytes:
    """Edit a unified hunk for `git apply --recount` without decoding source.

    An unselected line already present in the index becomes context. Drop an
    unselected line absent from the index, including its missing-newline marker.
    The source and destination exchange roles when unstaging.
    """
    header, _, body = hunk.partition(b"\n")
    result = [header]
    present = b"+" if reverse else b"-"
    omitted = False
    changed = False
    for row, line in enumerate(body.removesuffix(b"\n").split(b"\n"), 1):
        if line.startswith(b"\\"):
            if not omitted:
                result.append(line)
            continue
        omitted = False
        if line.startswith((b"+", b"-")):
            if row in selected:
                changed = True
            elif line.startswith(present):
                line = b" " + line[1:]
            else:
                omitted = True
                continue
        result.append(line)
    if not changed:
        raise OSError("Select at least one changed line")
    # A retained unterminated line cannot be followed by another line on
    # the same side of the patch. Joining them would silently alter source.
    for i, line in enumerate(result):
        if not line.startswith(b"\\") or i == len(result) - 1:
            continue
        if not result[i - 1].startswith(b"-") or not result[i + 1].startswith(b"+"):
            raise OSError("Select the entire replacement at the end of the file")
    return b"\n".join(result) + b"\n"


def split_patch(body: bytes) -> Patch | None:
    """Exclude additions, deletions, mode changes, submodules and binary diffs."""
    parts = re.split(rb"(?m)(?=^@@ -)", body)
    header = parts[0]
    if len(parts) < 2 or b"\ndiff --git " in body:
        return None
    if not re.fullmatch(
        rb"diff --git [^\n]+\nindex [0-9a-f]+\.\.[0-9a-f]+ 100(?:644|755)\n--- [^\n]+\n\+\+\+ [^\n]+\n",
        header,
    ):
        return None
    return Patch(header, tuple(parts[1:]))
