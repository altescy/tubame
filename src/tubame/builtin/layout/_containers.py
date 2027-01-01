"""Standard views that apply public geometry policies to a Group."""

from collections.abc import Callable, Iterable
from typing import Never

from tubame.core import Alignment, Group, View
from tubame.core.layout import Layers, Stack, Tracks


def HStack[M = Never](*children: View[M], gap: int = 0, alignment: Alignment = Alignment.top_leading) -> View[M]:
    """Place children left to right with a nonnegative gap in cells."""
    return Group(Stack("x", gap=gap, alignment=alignment), *children)


def VStack[M = Never](*children: View[M], gap: int = 0, alignment: Alignment = Alignment.top_leading) -> View[M]:
    """Place children top to bottom with a nonnegative gap in rows."""
    return Group(Stack("y", gap=gap, alignment=alignment), *children)


def ForEach[T, M](items: Iterable[T], *, key: Callable[[T], str], content: Callable[[T], View[M]]) -> View[M]:
    """Build a vertical list in one pass. Keys must be unique even for static rows."""
    rows: dict[str, View[M]] = {}
    for item in items:
        name = key(item)
        if not name:
            raise ValueError("item keys must be nonempty")
        if name in rows:
            raise ValueError("duplicate item key")
        rows[name] = content(item).scope(name)
    return VStack(*rows.values())


def Grid[M = Never](
    *children: View[M],
    columns: int | None = None,
    min_width: int = 20,
    gap: int = 0,
    alignment: Alignment = Alignment.top_leading,
) -> View[M]:
    """Place children in equal tracks, adapting column count to the available width."""
    return Group(Tracks(columns=columns, min_width=min_width, gap=gap, alignment=alignment), *children)


def ZStack[M = Never](*children: View[M], alignment: Alignment = Alignment.center) -> View[M]:
    """Paint back to front in the largest measured extent."""
    return Group(Layers(alignment=alignment), *children)


def Overlay[M](base: View[M], content: View[M], *, alignment: Alignment = Alignment.center) -> View[M]:
    """Align a clipped foreground inside the base without changing its size."""
    return Group(Layers(alignment=alignment, base_only=True), base, content)
