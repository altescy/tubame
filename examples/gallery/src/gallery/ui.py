"""Presentation helpers for this application."""

from typing import Never

from tubame import FlexibleText, Palette, Span, Style, View


def shortcuts(*actions: tuple[str, str]) -> View[Never]:
    """Keep the last action visible and omit whole lower-priority hints on small screens."""
    key = Style(foreground=Palette.primary, bold=True)
    widths = tuple(len(k) + 1 + len(label) for k, label in actions)

    def line(width: int) -> tuple[Span, ...]:
        result: list[Span] = []
        left = width - widths[-1]
        for (name, label), size in zip(actions[:-1], widths[:-1], strict=True):
            if size + 3 <= left:
                result.extend((Span(name, key), Span(f" {label}   ")))
                left -= size + 3
        name, label = actions[-1]
        return (*result, Span(name, key), Span(f" {label}"))

    return FlexibleText(line, natural_width=sum(widths) + 3 * (len(actions) - 1))
