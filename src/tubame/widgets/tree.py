"""Controlled disclosure tree. Keys are unique across the entire forest."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Never

from ..events import Key, KeyCode
from ..view import PressableRows, Text, View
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
    height: int | None = None,
) -> View[M]:
    """Activate to select; Space toggles branches and Left/Right close/open them."""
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

    def display(item: tuple[TreeNode[T], int], active: bool) -> View[Never]:
        node, depth = item
        marker = ("- " if node.key in expanded else "+ ") if node.children else "  "
        return marked(Text("  " * depth + marker + node.label), active)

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
    return focus_rows(id, body.map(deliver), height)
