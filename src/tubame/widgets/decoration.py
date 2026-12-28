"""Presentational widgets. Stateful interactions remain ordinary application messages."""

from typing import Never

from ..style import Border, Paint, Palette, Span, Style
from ..view import FlexibleText, Text, View

__all__ = ["Badge", "Divider", "Panel", "ProgressBar", "Rule"]


_PANEL_STYLE = Style(foreground=Palette.primary)


def Panel[M](
    content: View[M],
    *,
    title: str = "",
    border: Border = Border.rounded,
    style: Style = _PANEL_STYLE,
    padding: int = 0,
) -> View[M]:
    """Surround the content with optional inner padding and a titled outline."""
    inner = content.padding(padding) if padding else content
    return inner.border(border, title=title, style=style)


def Badge(label: str, *, color: Paint = Palette.primary) -> View[Never]:
    """A short, high-contrast label with a semantic accent."""
    if "\n" in label or "\r" in label:
        raise ValueError("badges must be single-line")
    return Text(f" {label} ").foreground(color).bold().reverse()


def Rule(*, color: Paint = Palette.muted) -> View[Never]:
    """A horizontal rule consuming the proposed width, or one cell when unconstrained."""
    return FlexibleText(lambda width: (Span("─" * width),), 1).foreground(color)


def Divider() -> View[Never]:
    """A default horizontal separator between sections."""
    return Rule()


def ProgressBar(value: float, *, color: Paint = Palette.primary, track: Paint = Palette.muted) -> View[Never]:
    """A one-row fraction in [0, 1]. Natural width is 12 cells."""
    if not 0 <= value <= 1:
        raise ValueError("progress must be between 0 and 1")

    def spans(width: int) -> tuple[Span, ...]:
        used = round(width * value)
        return Span("█" * used, Style(foreground=color)), Span("░" * (width - used), Style(foreground=track))

    return FlexibleText(spans, 12)
