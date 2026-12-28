"""Modal surfaces that compose with ordinary views and messages."""

from ..events import Key, KeyCode
from ..style import Palette
from ..view import Button, FocusGroup, HStack, Text, View, VStack
from .decoration import Panel


def Dialog[M](id: str, content: View[M], *, title: str, on_dismiss: M) -> View[M]:
    """A modal panel. Compose above the main content with ZStack."""
    pane = Panel(content, title=title).background(Palette.background)
    return FocusGroup(id, pane.bind(Key(KeyCode.ESCAPE), on_dismiss, priority=True), modal=True)


def Alert[M](
    id: str,
    message: str,
    *,
    title: str,
    on_confirm: M,
    on_cancel: M,
    confirm_label: str = "OK",
    cancel_label: str = "Cancel",
) -> View[M]:
    """A confirmation dialog with a safe initial focus on Cancel."""
    actions = HStack(
        Button("cancel", cancel_label, on_press=on_cancel), Button("confirm", confirm_label, on_press=on_confirm), gap=1
    )
    return Dialog(id, VStack(Text(message), actions, gap=1), title=title, on_dismiss=on_cancel)
