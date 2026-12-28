"""Controlled switches and a scrollable, multiline text editor."""

from collections.abc import Callable
from typing import Never

from ..events import Key, KeyCode
from ..view import EditableText, Pressable, ScrollView, Text, View


def _toggle[M](id: str, label: str, mark: str, checked: bool, on_change: Callable[[bool], M]) -> View[M]:
    def display(active: bool) -> View[Never]:
        return Text(("> " if active else "  ") + mark + " " + label).bold(active)

    return Pressable(id, display, on_press=not checked).map(on_change)


def Checkbox[M](id: str, label: str, checked: bool, *, on_change: Callable[[bool], M]) -> View[M]:
    """Propose the opposite value on activation."""
    return _toggle(id, label, "[x]" if checked else "[ ]", checked, on_change)


def Switch[M](id: str, label: str, enabled: bool, *, on_change: Callable[[bool], M]) -> View[M]:
    """Toggle on activation or set an explicit value with Left and Right."""
    return (
        _toggle(id, label, "[ ON]" if enabled else "[OFF]", enabled, bool)
        .bind(Key(KeyCode.LEFT), False)
        .bind(Key(KeyCode.RIGHT), True)
        .map(on_change)
    )


def TextArea[M](id: str, value: str, *, on_change: Callable[[str], M], height: int = 5, label: str = "") -> View[M]:
    """Edit LF-separated lines in a fixed-height viewport that follows the caret."""
    return ScrollView(EditableText(id, value, on_change=on_change, label=label, multiline=True), height=height)
