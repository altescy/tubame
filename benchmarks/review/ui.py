"""Presentation helpers for this application."""

from typing import Never

from tubame.builtin.layout import HStack
from tubame.builtin.widgets import Badge
from tubame.core import Palette, Spacer, Text, View


def heading(name: str, title: str, detail: str) -> View[Never]:
    """Keep the application name and context separate from changing counts."""
    return HStack(
        Badge(name),
        Text(title).bold(),
        Spacer(),
        Text(detail).foreground(Palette.muted),
        gap=1,
    ).frame(height=1)
