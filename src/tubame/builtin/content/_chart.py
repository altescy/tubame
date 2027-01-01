"""Width-aware charts for finite numeric samples."""

import math
from collections.abc import Iterable
from typing import Never

from tubame.builtin.layout import HStack, VStack
from tubame.core import FlexibleText, Paint, Palette, Span, Style, Text, View


def Sparkline(values: Iterable[float], *, color: Paint = Palette.primary) -> View[Never]:
    """Scale to the series range and retain the newest points on narrow screens."""
    samples = tuple(values)
    if not all(map(math.isfinite, samples)):
        raise ValueError("expected finite samples")
    if not samples:
        return Text("")
    lo, hi = min(samples), max(samples)
    scale = max(abs(lo), abs(hi)) or 1

    def glyph(value: float) -> str:
        if hi == lo:
            return "▄"
        fraction = (value / scale - lo / scale) / (hi / scale - lo / scale)
        return "▁▂▃▄▅▆▇█"[round(7 * fraction)]

    points = "".join(map(glyph, samples))
    return FlexibleText(
        lambda width: (Span(points[-width:] if width else "", Style(foreground=color)),), natural_width=len(points)
    )


def BarChart(values: Iterable[tuple[str, float]], *, color: Paint = Palette.primary) -> View[Never]:
    """Draw horizontal bars scaled to the largest nonnegative value."""
    data = tuple(values)
    if any(not math.isfinite(v) or v < 0 for _, v in data):
        raise ValueError("expected finite nonnegative values")
    maximum = max((v for _, v in data), default=0) or 1

    def bar(v: float) -> View[Never]:
        return FlexibleText(lambda w: (Span("█" * round(v / maximum * w), Style(foreground=color)),), natural_width=12)

    return HStack(
        VStack(*(Text(name).frame(height=1) for name, _ in data)),
        VStack(*(bar(v) for _, v in data)).expand(),
        VStack(*(Text(f"{v:g}").bold().frame(height=1) for _, v in data)),
        gap=1,
    )
