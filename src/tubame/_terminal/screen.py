"""Screen ownership and frame replacement for a single terminal session."""

from collections.abc import Callable
from dataclasses import dataclass

from .._render.paint import differences, intervals
from ..style import ColorDepth, Frame, Row
from .ansi import encode, encode_runs


def _update(previous: Frame | None, y: int, row: Row, depth: ColorDepth, *, full: bool) -> str:
    """Encode one changed row, starting each run from a known column."""
    origin = f"\x1b[{y + 1};1H" if full else "\r\x1b[2K"
    old = previous[y] if previous is not None and y < len(previous) else ()
    width = len(row)
    if not old or len(old) != width or width < 8:
        return origin + encode(row, depth)
    # Avoid a second scan for likely full replacements.
    if old[0] != row[0] and old[1] != row[1] and old[-1] != row[-1] and old[width // 2] != row[width // 2]:
        return origin + encode(row, depth)

    def run(start: int, end: int) -> tuple[str, Row]:
        if full:
            move = f"\x1b[{y + 1};{start + 1}H"
        else:
            move = "\r" + (f"\x1b[{start}C" if start else "")
        return move, row[start:end]

    ranges = intervals(old, row)
    start, end = ranges[0]
    parts: list[tuple[str, Row]] = []
    for left, right in ranges[1:]:
        # Six plain cells approximate one positioning sequence. Cap the
        # number of runs so a fragmented long link cannot inflate the patch.
        if left - end > 6:
            if len(parts) == 15:
                return origin + encode(row, depth)
            parts.append(run(start, end))
            start = left
        end = right
    if not parts and start == 0 and end == width:
        return origin + encode(row, depth)
    parts.append(run(start, end))
    patch = encode_runs(parts, depth)
    # Each terminal column needs at least one UTF-8 byte in a complete row.
    # Only pay for both encodings when repeated styles or links might lose.
    cost = len(patch.encode())
    if cost > len(origin) + width:
        whole = origin + encode(row, depth)
        if len(whole.encode()) <= cost:
            return whole
    return patch


def _up(count: int) -> str:
    return f"\x1b[{count}A" if count else ""


@dataclass(frozen=True, slots=True)
class Alternate:
    """Own every cell. Absolute coordinates never depend on the saved shell cursor."""

    def enter(self, height: int) -> str:
        return "\x1b[?1049h" + self.reset(height, height)

    def reset(self, height: int, physical_rows: int) -> str:
        return "\x1b[H\x1b[2J"

    def render(self, previous: Frame | None, rows: Frame, depth: ColorDepth) -> str:
        parts = [_update(previous, i, row, depth, full=True) + "\r" for i, row in differences(previous, rows)]
        return "".join(parts) + "\x1b[H" if parts else ""

    def leave(self, used: int, height: int) -> str:
        return "\x1b[?1049l"


@dataclass(frozen=True, slots=True)
class InPlace:
    """Own the suffix from the fresh line at entry, preserving preceding output."""

    keep: bool

    def enter(self, height: int) -> str:
        return "\r" + "\r\n" * (height - 1) + _up(height - 1)

    def grow(self, reserved: int, height: int) -> str:
        """Advance from the old bottom. Only line feeds beyond the margin scroll."""
        down = f"\x1b[{reserved - 1}B" if reserved > 1 else ""
        return down + "\r\n" * (height - reserved) + _up(height - 1)

    def reset(self, height: int, physical_rows: int) -> str:
        # Reflow can create more physical lines than the last logical frame.
        # Delete through the bottom margin. ED at the top can archive
        # the screen in scrollback on some emulators.
        return f"\r\x1b[{physical_rows}M" + self.enter(height)

    def render(self, previous: Frame | None, rows: Frame, depth: ColorDepth) -> str:
        parts: list[str] = []
        y = 0
        for i, row in differences(previous, rows):
            if i > y:
                parts.append(f"\x1b[{i - y}B")
            parts.append(_update(previous, i, row, depth, full=False))
            y = i
        return "".join(parts) + "\r" + _up(y) if parts else ""

    def leave(self, used: int, height: int) -> str:
        return "\r\n" * used if self.keep else f"\r\x1b[{height}M"


class Screen:
    """Commit the reservation and frame together only after successful output."""

    def __init__(
        self,
        write: Callable[[str], None],
        height: int,
        *,
        full: bool,
        keep: bool,
        mouse: bool = False,
        depth: ColorDepth = ColorDepth.ANSI16,
    ) -> None:
        self._write = write
        self._height = height
        self._surface = Alternate() if full else InPlace(keep)
        self._depth = depth
        self._mouse = mouse and full
        self._previous: Frame | None = None

    def enter(self) -> None:
        modes = "\x1b[?1002h\x1b[?1006h" if self._mouse else ""
        self._write(self._surface.enter(self._height) + modes + "\x1b[?25l\x1b[?2004h")

    def suspend(self, physical_rows: int) -> None:
        """Remove the old inline frame before another resize can reflow it."""
        if isinstance(self._surface, InPlace) and self._previous is not None and physical_rows > 0:
            self._write(self._surface.reset(1, physical_rows))
            self._previous = None

    def draw(self, rows: Frame, *, reservation: tuple[int, int] | None = None, grow_limit: int | None = None) -> None:
        """A physical resize resets the anchor; ordinary growth preserves row differences."""
        height = self._height
        previous = self._previous
        prefix = ""
        if reservation is not None:
            height, physical_rows = reservation
            if grow_limit is not None or not 1 <= height <= physical_rows:
                raise ValueError("invalid resize reservation")
            prefix = self._surface.reset(height, physical_rows)
            previous = None
        elif grow_limit is not None:
            if not isinstance(self._surface, InPlace) or max(height, len(rows)) > grow_limit:
                raise ValueError("invalid inline growth")
            if len(rows) > height:
                prefix = self._surface.grow(height, len(rows))
                height = len(rows)
        if len(rows) > height:
            raise ValueError("frame exceeds reserved height")
        output = prefix + self._surface.render(previous, rows, self._depth)
        if output:
            self._write(output)
        self._height = height
        self._previous = rows

    def leave(self) -> None:
        reset = "" if self._depth == ColorDepth.MONO else "\x1b[0m"
        modes = "\x1b[?1006l\x1b[?1002l" if self._mouse else ""
        self._write(
            modes + reset + "\x1b[?2004l" + self._surface.leave(len(self._previous or ()), self._height) + "\x1b[?25h"
        )
