"""Controlled disclosure tree. Keys are unique across the entire forest."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Never

from .._input import Key, KeyCode
from .._view import ControlState, PressableRows, Text, Themed, View
from ..style import Symbols, Theme
from .lists import focus_rows, marked


@dataclass(frozen=True, slots=True)
class TreeNode[T]:
    key: str
    label: str
    value: T
    children: tuple["TreeNode[T]", ...] = ()


@dataclass(frozen=True, slots=True)
class _Toggle:
    key: str
    opened: bool


def Tree[T, M](
    id: str,
    nodes: Iterable[TreeNode[T]],
    *,
    expanded: frozenset[str],
    on_toggle: Callable[[str, bool], M],
    on_select: Callable[[T], M],
    symbols: Symbols | None = None,
    selected_keys: frozenset[str] | None = None,
    empty: View[Never] | None = None,
    height: int | None = None,
) -> View[M]:
    """Activate to select; Space toggles branches and Left/Right close/open them.

    Mark selected_keys by node key, independently of expansion and focus.
    An empty forest can display a passive empty view."""
    seen: set[str] = set()
    visible: list[tuple[TreeNode[T], int]] = []
    pending = [(n, 0, True) for n in reversed(tuple(nodes))]
    while pending:
        node, depth, shown = pending.pop()
        if not node.key or node.key in seen:
            raise ValueError("tree keys must be nonempty and unique")
        seen.add(node.key)
        if shown:
            visible.append((node, depth))
        show_children = shown and node.key in expanded
        pending.extend((child, depth + 1, show_children) for child in reversed(node.children))

    def display(item: tuple[TreeNode[T], int], state: ControlState) -> View[Never]:
        node, depth = item

        def label(theme: Theme) -> View[Never]:
            marks = symbols or theme.symbols
            marker = (marks.expanded if node.key in expanded else marks.collapsed) if node.children else " "
            return Text(theme.marker(False) * depth + marker + " " + node.label)

        return marked(
            Themed(label), state.focused, None if selected_keys is None else node.key in selected_keys, symbols
        )

    def bindings(item: tuple[TreeNode[T], int]) -> dict[Key, _Toggle]:
        node, _ = item
        if not node.children:
            return {}
        return {
            Key(" "): _Toggle(node.key, node.key not in expanded),
            Key(KeyCode.LEFT): _Toggle(node.key, False),
            Key(KeyCode.RIGHT): _Toggle(node.key, True),
        }

    def deliver(action: TreeNode[T] | _Toggle) -> M:
        if isinstance(action, _Toggle):
            return on_toggle(action.key, action.opened)
        return on_select(action.value)

    body = PressableRows(
        visible, key=lambda item: item[0].key, content=display, on_press=lambda item: item[0], bindings=bindings
    )
    return focus_rows(id, body.map(deliver), height, empty)
