"""Model-driven status displays without timers or mutable buffers."""

from typing import Never

from .._view import Text, View
from ..style import Paint, Palette


def Spinner(
    tick: int,
    *,
    color: Paint = Palette.primary,
    frames: tuple[str, ...] = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"),
) -> View[Never]:
    """Show a frame at a model-owned tick. Use every() to drive a live spinner."""
    if not frames or any(frame.splitlines() != [frame] for frame in frames):
        raise ValueError("expected nonempty single-line frames")
    return Text(frames[tick % len(frames)]).foreground(color)
