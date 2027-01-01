"""Factories that group children and preserve focus order."""

from typing import Never

from .._render import geometry as geo
from ..layout import Layout
from .core import View, compose, scoped_view
from .routing import Routes


def Spacer(weight: int = 1) -> View[Never]:
    """Request a positive relative share of a stack's unused length."""
    spacer = geo.Spacer(weight)
    return View(Routes(), lambda _: geo.Tree(spacer))


def Group[M = Never](layout: Layout, *children: View[M]) -> View[M]:
    """Arrange children with a custom layout. Tab order follows declaration order."""
    return compose(layout, children)


def FocusGroup[M](name: str, content: View[M], *, modal: bool = False) -> View[M]:
    """Prefix paths and contain arrow navigation. A modal group also captures Tab and bindings."""
    return scoped_view(content, name, group=True, modal=modal)
