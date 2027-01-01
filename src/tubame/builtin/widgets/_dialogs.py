"""Modal surfaces that compose with ordinary views and messages."""

from tubame.builtin.layout import HStack, VStack
from tubame.core import Border, FocusGroup, KeyCode, Palette, Style, Text, View

from ._decoration import PANEL_STYLE, Panel
from ._forms import Button, ButtonVariant


def Dialog[M](
    id: str,
    content: View[M],
    *,
    title: str,
    on_dismiss: M,
    border: Border | None = None,
    padding: int = 0,
    style: Style = PANEL_STYLE,
) -> View[M]:
    """A modal panel. Compose above the main content with ZStack."""
    pane = Panel(content, title=title, border=border, padding=padding, style=style).background(Palette.background)
    return FocusGroup(id, pane.bind(KeyCode.ESCAPE, on_dismiss, priority=True), modal=True)


def Alert[M](
    id: str,
    message: str,
    *,
    title: str,
    on_confirm: M,
    on_cancel: M,
    confirm_label: str = "OK",
    cancel_label: str = "Cancel",
    confirm_variant: ButtonVariant = ButtonVariant.primary,
) -> View[M]:
    """A confirmation dialog with a safe initial focus on Cancel."""
    actions = HStack(
        Button("cancel", cancel_label, on_press=on_cancel),
        Button("confirm", confirm_label, on_press=on_confirm, variant=confirm_variant),
        gap=1,
    )
    return Dialog(id, VStack(Text(message), actions, gap=1), title=title, padding=1, on_dismiss=on_cancel)
