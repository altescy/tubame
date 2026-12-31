"""Bounded reuse of callback-free rows and passive groups across two frames."""

from collections.abc import Callable

from ..layout import Layers, Proposal, Stack, Tracks
from ..layout._bounds import Bounds, FrameLayout
from ..style import Color, Palette, Span, Style
from .geometry import Box, Element, Group, Reuse, Spacer, Text

type Key = tuple[tuple[str, ...] | int, Proposal]
type Entries = dict[Key, tuple[Group, Box]]

# Bound both proposal count and retained input. A very long text row can
# otherwise keep a large unbounded-height glyph tree alive across draws.
MAX_ENTRIES = 256
MAX_UNITS = 65536


def _plain(style: Style) -> bool:
    return (
        type(style) is Style
        and (style.foreground is None or type(style.foreground) in (Color, Palette))
        and (style.background is None or type(style.background) in (Color, Palette))
    )


def _budget(node: Element, remaining: int) -> int:
    """Return remaining budget, or -1 before comparing an opaque subtree."""
    if remaining <= 0 or not _plain(node.style):
        return -1
    remaining -= 1
    if type(node) is Spacer:
        return remaining if type(node.weight) is int else -1
    if isinstance(node, Text):
        if node.editor is not None or node.caret is not None:
            return -1
        if node.target is not None:
            # Glyph hit areas carry only a path. Dispatch still uses the live routes.
            for part in node.target:
                if type(part) is not str:
                    return -1
                remaining -= len(part)
            if remaining < 0:
                return -1
        for span in node.spans:
            if type(span) is not Span or type(span.text) is not str or not _plain(span.style):
                return -1
            if span.link is not None and type(span.link) is not str:
                return -1
            remaining -= 1 + len(span.text) + len(span.link or "")
            if remaining < 0:
                return -1
        return remaining
    if (
        not isinstance(node, Group)
        or type(node.layout) not in (Stack, Tracks, Layers, FrameLayout)
        or node.outline is not None
    ):
        return -1
    layout = node.layout
    if isinstance(layout, FrameLayout) and (type(layout.x) is not Bounds or type(layout.y) is not Bounds):
        return -1
    for child in node.children:
        if isinstance(child, Group) and (child.ordinal is not None or child.target is not None):
            return -1
        remaining = _budget(child, remaining)
        if remaining < 0:
            return -1
    return remaining


# A per-factory token carries no reference to a builder or its captured model.
type RowKey = tuple[object, tuple[str, ...], int, bool, bool]
type Rows = dict[RowKey, Group]


class Projections:
    """Share rows within a draw; retain only eligible groups for the next draw."""

    def __init__(self, previous: Rows) -> None:
        self.previous = previous
        self.candidates: dict[RowKey, Element] = {}

    def lookup(self, key: RowKey) -> Element | None:
        return self.candidates.get(key) or self.previous.get(key)

    def record(self, key: RowKey, root: Element) -> None:
        if len(self.candidates) < MAX_ENTRIES:
            self.candidates[key] = root

    def finish(self, entries: Entries) -> Rows:
        allowed = {id(node) for node, _ in entries.values()}
        return {k: g for k, g in self.candidates.items() if isinstance(g, Group) and id(g) in allowed}


class Measurements:
    """Collect one draw's entries. Only the resulting dictionary survives the draw."""

    def __init__(self, previous: Entries) -> None:
        self.previous = previous
        self.current: Entries = {}
        self.remaining = MAX_UNITS
        self.slots: dict[int, int] = {}

    def bind(self, root: Element) -> Reuse:
        """Number static groups before layout so cache hits cannot shift later slots."""
        self.slots.clear()
        self._index(root, MAX_ENTRIES)
        return self.measure

    def _index(self, node: Element, left: int) -> int:
        left -= 1
        if not isinstance(node, Group) or node.target is not None or node.ordinal is not None:
            return left
        if node.children and type(node.layout) in (Stack, Tracks, Layers, FrameLayout):
            self.slots.setdefault(id(node), len(self.slots))
        for child in node.children:
            if not left:
                break
            left = self._index(child, left)
        return left

    def measure(self, node: Group, p: Proposal, compute: Callable[[Group, Proposal], Box]) -> Box:
        path: tuple[str, ...] | int | None = node.target
        if path is None:
            if node.ordinal is None:
                path = self.slots.get(id(node))
            else:
                # The empty prefix cannot collide with a live control.
                path = ("", str(node.ordinal))
        if (
            path is None
            or type(p) is not Proposal
            or (p.width is None and not isinstance(path, int))
            or len(self.current) >= MAX_ENTRIES
            or not self.remaining
        ):
            return compute(node, p)
        budget = self.remaining
        if isinstance(path, tuple):
            if any(type(part) is not str for part in path):
                return compute(node, p)
            budget -= sum(map(len, path))
        left = _budget(node, budget)
        if left < 0:
            return compute(node, p)
        cost = self.remaining - left
        key = (path, p)
        prior = self.current.get(key) or self.previous.get(key)
        if prior is not None and (prior[0] is node or prior[0] == node):
            entry = (node, prior[1])
        else:
            entry = (node, compute(node, p))
        # A miss may have admitted smaller groups while measuring the parent.
        if cost <= self.remaining and len(self.current) < MAX_ENTRIES:
            self.remaining -= cost
            self.current[key] = entry
        return entry[1]
