"""Model-driven status and history displays without timers or mutable buffers."""

from collections import deque
from collections.abc import Iterable
from typing import Never

from ..style import Palette, RichText, Span
from ..view import ScrollView, Text, View, VStack


def Spinner(tick: int, *, frames: tuple[str, ...] = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")) -> View[Never]:
    """Show a frame at a model-owned tick. Use every() to drive a live spinner."""
    if not frames or any(not frame or "\n" in frame for frame in frames):
        raise ValueError("expected nonempty single-line frames")
    return Text(frames[tick % len(frames)]).foreground(Palette.primary)


def LogView(
    entries: Iterable[str | Span | RichText], *, height: int = 8, offset: int | None = None, limit: int | None = None
) -> View[Never]:
    """Follow the last wrapped row by default; limit retains the newest entries."""
    if limit is not None and limit < 1:
        raise ValueError("expected positive history limit")
    history = entries if limit is None else deque(entries, maxlen=limit)
    return ScrollView(VStack(*(Text(entry) for entry in history)), height=height, offset=offset, follow_focus=False)
