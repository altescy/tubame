"""Presentational widgets. Stateful interactions remain ordinary application messages."""

from typing import Never

from .._view import FlexibleText, Text, Themed, View
from ..style import Border, Paint, Palette, Span, Style, Theme

__all__ = ["PANEL_STYLE", "Badge", "Panel", "ProgressBar", "Rule"]


PANEL_STYLE = Style(foreground=Palette.muted)


def Panel[M](
    content: View[M],
    *,
    title: str = "",
    border: Border | None = None,
    style: Style = PANEL_STYLE,
    focused: Style | None = None,
    padding: int = 0,
) -> View[M]:
    """Surround the content with optional inner padding and a titled outline."""
    inner = content.padding(padding) if padding else content
    return inner.border(border, title=title, style=style, focused=focused)


def Badge(label: str, *, color: Paint = Palette.primary) -> View[Never]:
    """A short, high-contrast label with a semantic accent."""
    if label and label.splitlines() != [label]:
        raise ValueError("badges must be single-line")
    return Text(f" {label} ").foreground(color).bold().reverse()


def Rule(*, color: Paint = Palette.muted) -> View[Never]:
    """A horizontal rule consuming the proposed width, or one cell when unconstrained."""
    return Themed(lambda t: FlexibleText(lambda width: (Span(t.symbols.rule * width),), natural_width=1)).foreground(
        color
    )


def ProgressBar(value: float, *, color: Paint = Palette.primary, track: Paint = Palette.muted) -> View[Never]:
    """A one-row fraction in [0, 1]. Natural width is 12 cells."""
    if not 0 <= value <= 1:
        raise ValueError("progress must be between 0 and 1")

    def bar(theme: Theme) -> View[Never]:
        marks = theme.symbols

        def spans(width: int) -> tuple[Span, ...]:
            if marks.fill == "█":
                whole, fraction = divmod(round(8 * width * value), 8)
                fill = "█" * whole + ("", "▏", "▎", "▍", "▌", "▋", "▊", "▉")[fraction]
            else:
                fill = marks.fill * round(width * value)
            return Span(fill, Style(foreground=color)), Span(marks.track * (width - len(fill)), Style(foreground=track))

        return FlexibleText(spans, natural_width=12)

    return Themed(bar)
