"""Selectable rows shared by lists, tables and trees."""

from collections.abc import Callable, Iterable
from functools import lru_cache
from typing import Never

from tubame.builtin.layout import HStack
from tubame.core import ControlState, FocusGroup, Palette, PressableRows, ScrollView, Symbols, Text, Theme, Themed, View


# Many visible rows share one indent. Cache only the short mark, never item text.
@lru_cache(maxsize=16)
def _prefix(mark: str) -> View[Never]:
    return Text(mark)


_MARKER = Themed(lambda t: _prefix(t.marker(True)))
_INDENT = Themed(lambda t: _prefix(t.marker(False)))


def row_prefix(active: bool, selected: bool | None, symbols: Symbols | None = None) -> View[Never]:
    """Reserve the same space in headers and rows for both indicators."""
    if selected is None:
        return _MARKER if active else _INDENT

    def indicator(theme: Theme) -> View[Never]:
        mark = (symbols or theme.symbols).marked if selected else " "
        return _prefix(theme.marker(active) + mark + " ")

    return Themed(indicator)


def marked(
    body: View[Never], active: bool, selected: bool | None = None, symbols: Symbols | None = None
) -> View[Never]:
    line = HStack(row_prefix(active, selected, symbols), body.expand())
    return line.foreground(Palette.primary).reverse() if active else line


def focus_rows[M](id: str, body: View[M], height: int | None, empty: View[Never] | None) -> View[M]:
    if empty is not None:
        if not empty.is_passive:
            raise ValueError("empty collection content must be passive")
        if body.is_passive:
            body = empty
    return FocusGroup(id, body if height is None else ScrollView(body, height=height))


def ListView[T, M](
    id: str,
    items: Iterable[T],
    *,
    key: Callable[[T], str],
    content: Callable[[T], View[Never]],
    on_select: Callable[[T], M],
    selected_keys: frozenset[str] | None = None,
    empty: View[Never] | None = None,
    height: int | None = None,
) -> View[M]:
    """Make each passive row focusable, preserving the item key across reorder.

    Pass selected_keys to mark model-owned choices independently of focus.
    None hides the mark column. Empty inputs show the optional passive empty view.
    Keys and routes are eager. Pure content builders may run zero or more
    times during projection; keep their inputs immutable.
    """
    if selected_keys is None:
        body = PressableRows(
            items, key=key, content=lambda item, state: marked(content(item), state.focused), on_press=on_select
        )
    else:
        # Capture the key once, even for one-shot inputs and repeated projections.
        def display(pair: tuple[str, T], state: ControlState) -> View[Never]:
            return marked(content(pair[1]), state.focused, pair[0] in selected_keys)

        body = PressableRows(
            ((key(item), item) for item in items),
            key=lambda pair: pair[0],
            content=display,
            on_press=lambda pair: on_select(pair[1]),
        )
    return focus_rows(id, body, height, empty)
