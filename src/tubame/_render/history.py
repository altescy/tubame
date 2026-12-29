"""Immutable text measurements for physical-line scrolling through a finite log."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from ..layout import Size
from ..style import RichText, Span
from .cells import glyphs

type Entry = str | Span | RichText
# A single narrow line needs only its length. Otherwise store positive cell
# widths in order, with a zero separating explicit lines (including empty ones).
type Shape = int | bytes
_ASCII_MIDDLE = re.compile(r"(?<=[ -~])([ -~]+)(?=[ -~])")


def _shape(text: str, fragments: dict[str, bytes]) -> Shape:
    if text.isascii() and "\n" not in text:
        return len(text)
    # Cut only between consecutive printable ASCII characters. Keep both
    # edges of a run with adjacent clusters (prepend marks, combining marks,
    # keycaps). This lets changing IDs share the surrounding Unicode widths.
    parts: list[bytes] = []
    for index, part in enumerate(_ASCII_MIDDLE.split(text)):
        if index % 2:
            parts.append(b"\1" * len(part))
            continue
        widths = fragments.get(part)
        if widths is None:
            widths = b"\0".join(bytes(n for _, n in glyphs(line) if n) for line in part.split("\n"))
            if len(fragments) < 128 and len(part) <= 256:
                fragments[part] = widths
        parts.append(widths)
    return b"".join(parts)


def _extent(shape: Shape, width: int | None) -> tuple[int, int]:
    """Count rows without creating styled glyphs. A wide glyph cannot straddle a wrap."""
    if isinstance(shape, int):
        if width is None or shape <= width:
            return shape, 1
        return width, (shape + width - 1) // width
    widest = column = 0
    rows = 1
    for cells in shape:
        if width == 1 and cells == 2:
            cells = 1
        if not cells or (width is not None and column + cells > width):
            widest = max(widest, column)
            column = 0
            rows += 1
        column += cells
    return max(widest, column), rows


@dataclass(frozen=True, slots=True)
class History:
    """Retain content separately from runs of equal cell widths and line breaks."""

    entries: tuple[Entry, ...]
    runs: tuple[tuple[int, Shape], ...]
    natural: Size

    @classmethod
    def build(cls, entries: tuple[Entry, ...]) -> "History":
        runs: list[tuple[int, Shape]] = []
        fragments: dict[str, bytes] = {}
        width = height = run_height = 0
        for i, entry in enumerate(entries):
            text = entry if isinstance(entry, str) else entry.text if isinstance(entry, Span) else entry.plain
            shape = _shape(text, fragments)
            if not runs or runs[-1][1] != shape:
                runs.append((i, shape))
                w, run_height = _extent(shape, None)
                width = max(width, w)
            height += run_height
        return cls(entries, tuple(runs), Size(width, height))

    def measure(self, width: int | None) -> Size:
        if width == 0:
            return Size(0, 0)
        if width is None or self.natural.width <= width:
            return self.natural
        widest = height = 0
        stop = len(self.entries)
        for first, shape in reversed(self.runs):
            w, h = _extent(shape, width)
            widest = max(widest, w)
            height += h * (stop - first)
            stop = first
        return Size(widest, height)

    def visible(self, width: int | None, size: Size, top: int, height: int) -> Iterator[tuple[int, Entry]]:
        """Yield intersecting entries at absolute row positions, including partial edges."""
        if not height or not size.height:
            return
        bottom = min(size.height, top + height)
        if size.height == len(self.entries):
            for i in range(top, bottom):
                yield i, self.entries[i]
            return
        # Walk from the nearer edge. A run of equal shapes has a uniform
        # wrapped height, so even large jumps can skip it in one step.
        tail = top > size.height - bottom
        edge = size.height if tail else 0
        count = len(self.runs)
        indices = range(count - 1, -1, -1) if tail else range(count)
        for i in indices:
            first, shape = self.runs[i]
            stop = self.runs[i + 1][0] if i + 1 < count else len(self.entries)
            _, h = _extent(shape, width)
            extent = h * (stop - first)
            start = edge - extent if tail else edge
            edge = start if tail else start + extent
            begin = max(0, (top - start) // h)
            end = min(stop - first, (bottom - start + h - 1) // h)
            for j in range(begin, end):
                yield start + j * h, self.entries[first + j]
            if (tail and edge <= top) or (not tail and edge >= bottom):
                break
