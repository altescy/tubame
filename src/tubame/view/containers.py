"""Factories that group children and preserve focus order."""

from collections.abc import Callable, Iterable
from typing import Never

from .. import layout as policies
from .._render import geometry as geo
from ..layout import Alignment, Layout
from .core import View, segment
from .routing import Routes


def Spacer(weight: int = 1) -> View[Never]:
    """Request a positive relative share of a stack's unused length."""
    spacer = geo.Spacer(weight)
    return View(Routes(), lambda _: geo.Tree(spacer))


def Group[M](layout: Layout, *children: View[M]) -> View[M]:
    """Arrange children with a custom layout. Tab order follows declaration order."""
    return View.compose(layout, children)


def HStack[M](*children: View[M], gap: int = 0, alignment: Alignment = Alignment.top_leading) -> View[M]:
    """Place children left to right with a nonnegative gap in cells."""
    return Group(policies.Stack("x", gap, alignment), *children)


def VStack[M](*children: View[M], gap: int = 0, alignment: Alignment = Alignment.top_leading) -> View[M]:
    """Place children top to bottom with a nonnegative gap in rows."""
    return Group(policies.Stack("y", gap, alignment), *children)


def ForEach[T, M](items: Iterable[T], *, key: Callable[[T], str], content: Callable[[T], View[M]]) -> View[M]:
    """Build a vertical list in one pass. Keys must be unique even for static rows."""
    rows: dict[str, View[M]] = {}
    for item in items:
        name = segment(key(item))
        if name in rows:
            raise ValueError("duplicate item key")
        rows[name] = content(item).scope(name)
    return VStack(*rows.values())


def Grid[M](
    *children: View[M],
    columns: int | None = None,
    min_width: int = 20,
    gap: int = 0,
    alignment: Alignment = Alignment.top_leading,
) -> View[M]:
    """Place children in equal tracks, adapting column count to the available width."""
    return Group(policies.Tracks(columns, min_width, gap, alignment), *children)


def ZStack[M](*children: View[M], alignment: Alignment = Alignment.center) -> View[M]:
    """Paint back to front in the largest measured extent."""
    return Group(policies.Layers(alignment), *children)


def Overlay[M](base: View[M], content: View[M], *, alignment: Alignment = Alignment.center) -> View[M]:
    """Align a clipped foreground inside the base without changing its size."""
    return Group(policies.Layers(alignment, base_only=True), base, content)


def FocusGroup[M](name: str, content: View[M], *, modal: bool = False) -> View[M]:
    """Scope directional navigation. A modal group also captures Tab and bindings."""
    return content.scope(name, group=True, modal=modal)


def ScrollView[M](content: View[M], *, height: int, offset: int | None = 0, follow_focus: bool = True) -> View[M]:
    """Reserve a vertical region, using None to follow the wrapped bottom."""
    return content.scroll(height=height, offset=offset, follow_focus=follow_focus)
