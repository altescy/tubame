"""Translate editor offsets and terminal columns only for pointer or vertical input."""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

from ..layout import Proposal
from ..style import Span
from .cells import cluster_glyph, columns, wrap
from .grapheme import boundaries


def _widths(text: str) -> Iterator[tuple[int, int]]:
    """Yield original code point offsets alongside normalized glyph widths."""
    if text.isascii():
        for i, ch in enumerate(text):
            yield i, -1 if ch == "\n" else 1
        return
    for start, end in pairwise(boundaries(text)):
        yield start, -1 if text[start] == "\n" else cluster_glyph(text[start:end])[1]


@dataclass(frozen=True, slots=True)
class Editor:
    text: str
    start: int
    marker: int
    covered: int  # Source code points under the block; zero for an inserted marker.
    monochrome: bool

    def parts(self, *, through_marker: bool = False) -> tuple[Span, ...]:
        """Label, value and marker have independent grapheme boundaries."""
        end = self.marker + max(1, self.covered)
        return (
            Span(self.text[: self.start]),
            Span(self.text[self.start : self.marker]),
            Span(self.text[self.marker : end]),
            Span("" if through_marker else self.text[end:]),
        )

    def _positions(self, *, display: bool) -> Iterator[tuple[int, int]]:
        parts = (
            self.parts()
            if display
            else (
                Span(self.text[: self.start]),
                Span(self.text[self.start : self.marker] + self.text[self.marker + int(not self.covered) :] + "\n"),
            )
        )
        offset = 0
        for part in parts:
            for i, n in _widths(part.text):
                yield offset + i, n
            offset += len(part.text)

    def click(self, width: int | None, x: int, y: int) -> int | None:
        """Both cells of a wide glyph select its leading insertion boundary."""
        if width and self.text.isascii() and "\n" not in self.text:
            offset = y * width + x
            if not 0 <= x < width or y < 0 or offset >= len(self.text):
                return None
            return max(0, offset - self.start - int(not self.covered and offset > self.marker))
        row = col = 0
        for i, n in self._positions(display=True):
            if n < 0:
                row, col = row + 1, 0
                continue
            if width is not None and n > width:
                n = 1
            if width is not None and col + n > width:
                row, col = row + 1, 0
            if row > y:
                break
            if row == y and col <= x < col + n:
                return max(0, i - self.start - int(not self.covered and i > self.marker))
            col += n
        return None

    def vertical(self, width: int | None, delta: int) -> int:
        """Find the nearest insertion column in the adjacent wrapped row."""
        if width and self.text.isascii() and "\n" not in self.text:
            # Every byte occupies one cell, including the displayed marker.
            row, column = divmod(self.marker, width)
            start = (row + delta) * width
            low = max(self.start, start)
            high = min(len(self.text) - int(not self.covered), start + width - 1)
            if low > high:
                return self.marker - self.start
            return min(high, max(low, start + column)) - self.start
        prefix = wrap(self.parts(through_marker=True), Proposal(width), isolated=True)
        cursor = self.marker - self.start
        if not prefix:
            return cursor
        target = len(prefix) - 1 + delta
        # Use the leading column of the entire cluster, including after a soft wrap.
        wanted = columns(prefix[-1][:-1])
        row = col = 0
        distance = None
        for i, n in self._positions(display=False):
            if width is not None and n > width:
                n = 1
            advance = n if not self.monochrome and n > 0 else 1
            y, x = (row + 1, 0) if width is not None and col + advance > width else (row, col)
            if y > target:
                break
            if i >= self.start and y == target and n != 0:
                diff = abs(x - wanted)
                if distance is None or diff < distance:
                    distance, cursor = diff, i - self.start
            if n < 0:
                row, col = row + 1, 0
            elif n:
                if width is not None and col + n > width:
                    row, col = row + 1, 0
                col += n
        return cursor
