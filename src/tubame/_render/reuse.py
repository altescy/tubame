"""Bounded reuse of projected, callback-free control rows across two frames."""

from collections.abc import Callable

from ..layout import Layers, Proposal, Stack, Tracks
from ..layout._bounds import Bounds, FrameLayout
from ..style import Color, Palette, Span, Style
from .geometry import Box, Element, Group, Text

type Key = tuple[tuple[str, ...], Proposal]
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
    if isinstance(node, Text):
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
        if isinstance(child, (Group, Text)) and child.target is not None:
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

    def measure(self, node: Group, p: Proposal, compute: Callable[[Group, Proposal], Box]) -> Box:
        path = node.target
        if path is None and node.ordinal is not None:
            # The empty prefix cannot collide with a live control. Equality
            # of the whole projection is required even for matching ordinals.
            path = ("", str(node.ordinal))
        if (
            path is None
            or type(p) is not Proposal
            or p.width is None
            or len(self.current) >= MAX_ENTRIES
            or not self.remaining
        ):
            return compute(node, p)
        if any(type(part) is not str for part in path):
            return compute(node, p)
        left = _budget(node, self.remaining - sum(map(len, path)))
        if left < 0:
            return compute(node, p)
        key = (path, p)
        prior = self.current.get(key) or self.previous.get(key)
        if prior is not None and (prior[0] is node or prior[0] == node):
            entry = (node, prior[1])
        else:
            entry = (node, compute(node, p))
        self.remaining = left
        self.current[key] = entry
        return entry[1]
