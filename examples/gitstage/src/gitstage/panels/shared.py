"""Common panel borders and empty states."""

from typing import Never

from tubame.builtin.widgets import Panel
from tubame.core import Border, Palette, Style, Text, View

from gitstage.messages import Msg


def empty(text: str) -> View[Never]:
    """One quiet line for a panel with nothing to show."""
    return Text(f" {text}").foreground(Palette.muted).expand(vertical=True)


def outline(body: View[Msg], title: str, active: bool) -> View[Msg]:
    edge = Style(foreground=Palette.success if active else Palette.muted, bold=active)
    return Panel(body, title=title, border=Border.heavy if active else Border.rounded, style=edge, focused=edge)
