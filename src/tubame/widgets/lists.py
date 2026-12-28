"""Selectable rows shared by lists, tables and trees."""

from collections.abc import Callable, Iterable
from typing import Never

from ..view import FocusGroup, HStack, PressableRows, ScrollView, Text, View

_MARKER = Text("> ")
_INDENT = Text("  ")


def marked(body: View[Never], active: bool) -> View[Never]:
    line = HStack(_MARKER if active else _INDENT, body.expand())
    return line.reverse() if active else line


def focus_rows[M](id: str, body: View[M], height: int | None) -> View[M]:
    return FocusGroup(id, body if height is None else ScrollView(body, height=height))


def ListView[T, M](
    id: str,
    items: Iterable[T],
    *,
    key: Callable[[T], str],
    content: Callable[[T], View[Never]],
    on_select: Callable[[T], M],
    height: int | None = None,
) -> View[M]:
    """Make each passive row focusable, preserving the item key across reorder.

    Keys and routes are eager. Pure content builders may run zero or more
    times during projection; keep their inputs immutable.
    """
    body = PressableRows(items, key=key, content=lambda item, active: marked(content(item), active), on_press=on_select)
    return focus_rows(id, body, height)
