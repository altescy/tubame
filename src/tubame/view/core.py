"""Declarative controls. Input bindings and geometry are built together."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from typing import Generic, Never, TypeVar

from .. import layout as policies
from .._events import Emit, Path
from .._render import geometry as geo
from .._render.cells import columns, wrap
from ..events import Input, Key, MouseButton
from ..layout import Alignment, Child, Layout, Plan, Proposal, Size
from ..style import Border, Paint, RichText, Span, Style
from .routing import EMPTY, Context, Reply, Routes, combine

__all__ = ["FlexibleText", "Text", "View"]
_BORDER_STYLE = Style()
M_co = TypeVar("M_co", covariant=True)


def segment(name: str) -> str:
    if not name:
        raise ValueError("IDs, keys and scope names must be nonempty")
    return name


@dataclass(frozen=True, slots=True)
class View(Generic[M_co]):  # noqa: UP046 - covariance permits heterogeneous view trees
    """A value describing presentation and input. Construct via the view factories."""

    _routes: Routes[M_co]
    _project: Callable[[Context], geo.Tree]

    def map[N](self, lift: Callable[[M_co], N]) -> "View[N]":
        """Transform messages while preserving placement and focus identity."""
        return View(self._routes.map(lift), self._project)

    def bind[N](self, key: Key | MouseButton, message: N, *, priority: bool = False) -> "View[M_co|N]":
        """Bind within the active subtree. Priority bindings precede control input."""
        return View(self._routes.bind(key, message, priority), self._project)

    def scope(self, name: str, *, group: bool = False, modal: bool = False) -> "View[M_co]":
        """Prefix every descendant control path."""
        routes = self._routes.scope(segment(name), group=group)
        routes = replace(routes, modal=modal or routes.modal)
        rows = self._project
        if isinstance(rows, RowProjection) and not routes.modal:

            def scoped(ctx: Context, start: int, stop: int | None) -> geo.Tree:
                return rows.project(replace(ctx, prefix=(*ctx.prefix, name)), start, stop)

            return View(routes, RowProjection(scoped, rows.count))

        def project(ctx: Context) -> geo.Tree:
            return self._project(replace(ctx, prefix=(*ctx.prefix, name)))

        return View(routes, project)

    def scroll(self, *, height: int, offset: int | None = 0, follow_focus: bool = True) -> "View[M_co]":
        """Clip a vertical viewport and optionally reveal its active descendant."""
        if height < 1 or (offset is not None and offset < 0):
            raise ValueError("expected positive height and nonnegative offset")

        if offset == 0 and follow_focus and isinstance(self._project, RowProjection) and self._project.count > height:
            return View(self._routes, self._project.window(height, self._routes))

        def project(ctx: Context) -> geo.Tree:
            child = self._project(ctx)
            node = geo.Scroll(child, height, offset, follow_focus)
            return geo.Tree(node, None if child.selected is None else (0, *child.selected))

        return View(self._routes, project)

    def style(self, style: Style) -> "View[M_co]":
        """Overlay local attributes. Descendants inherit fields they do not specify."""

        def project(path: Context) -> geo.Tree:
            tree = self._project(path)
            return replace(tree, root=replace(tree.root, style=tree.root.style.merge(style)))

        return View(self._routes, project)

    def foreground(self, color: Paint) -> "View[M_co]":
        return self.style(Style(foreground=color))

    def background(self, color: Paint) -> "View[M_co]":
        return self.style(Style(background=color))

    def bold(self, enabled: bool = True) -> "View[M_co]":
        return self.style(Style(bold=enabled))

    def dim(self, enabled: bool = True) -> "View[M_co]":
        return self.style(Style(dim=enabled))

    def italic(self, enabled: bool = True) -> "View[M_co]":
        return self.style(Style(italic=enabled))

    def underline(self, enabled: bool = True) -> "View[M_co]":
        return self.style(Style(underline=enabled))

    def reverse(self, enabled: bool = True) -> "View[M_co]":
        return self.style(Style(reverse=enabled))

    def border(self, border: Border = Border.light, *, title: str = "", style: Style = _BORDER_STYLE) -> "View[M_co]":
        """Wrap content in a one-cell outline. Its style only affects edges and title."""
        if "\n" in title or "\r" in title:
            raise ValueError("border titles must be single-line")
        label = wrap((Span(" " + title + " "),), Proposal())[0] if title else ()
        outline = geo.Outline(border, label, style)
        inset = policies.padding(1)
        minimum = columns(label) + 4 if label else 2

        def layout(p: Proposal, children: tuple[Child, ...]) -> Plan:
            plan = inset(p, children)
            width = policies.cap(max(minimum, plan.size.width), p.width)
            return Plan(Size(width, plan.size.height), plan.slots)

        def project(path: Context) -> geo.Tree:
            child = self._project(path)
            selected = None if child.selected is None else (0, *child.selected)
            return geo.Tree(geo.Group(layout, (child.root,), outline=outline), selected)

        return View(self._routes, project)

    def padding(self, n: int = 1) -> "View[M_co]":
        """Inset all edges by n nonnegative cells."""
        return View.compose(policies.padding(n), (self,))

    def frame(
        self,
        *,
        width: int | None = None,
        height: int | None = None,
        min_width: int = 0,
        max_width: int | None = None,
        min_height: int = 0,
        max_height: int | None = None,
        alignment: Alignment = Alignment.top_leading,
    ) -> "View[M_co]":
        """Constrain the outer size and align content inside it."""
        return View.compose(
            policies.frame(
                width=width,
                height=height,
                min_width=min_width,
                max_width=max_width,
                min_height=min_height,
                max_height=max_height,
                alignment=alignment,
            ),
            (self,),
        )

    def expand(
        self,
        *,
        horizontal: bool = True,
        vertical: bool = False,
        weight: int = 1,
        alignment: Alignment = Alignment.top_leading,
    ) -> "View[M_co]":
        """Fill bounded axes, sharing stack surplus by weight."""
        return View.compose(
            policies.expand(horizontal=horizontal, vertical=vertical, weight=weight, alignment=alignment), (self,)
        )

    @property
    def modal(self) -> bool:
        return self._routes.modal

    def resolve(self, requested: Path | None) -> Path | None:
        return self._routes.resolve(requested)

    def route(
        self, path: Path | None, event: Input, cursor: int | None, *, hit: Path | None = None
    ) -> tuple[Path | None, Reply[M_co]]:
        return self._routes.dispatch(path, event, cursor, hit=hit)

    def dispatch(self, path: Path | None, key: str | Key) -> tuple[Path | None, Emit[M_co] | None]:
        focus, reply = self.route(path, Key(key) if isinstance(key, str) else key, None)
        return focus, reply.message

    def project(self, path: Path | None, cursor: int | None = None) -> geo.Tree:
        return self._project(Context(path, cursor))

    @staticmethod
    def compose[M](layout: Layout, children: tuple["View[M]", ...]) -> "View[M]":
        routes = combine(tuple(child._routes for child in children))

        def project(ctx: Context, start: int = 0, stop: int | None = None) -> geo.Tree:
            trees = tuple(c._project(ctx) for c in children[start:stop])
            selected = next(((i, *t.selected) for i, t in enumerate(trees) if t.selected is not None), None)
            return geo.Tree(geo.Group(layout, tuple(t.root for t in trees)), selected)

        if (
            type(layout) is policies.Stack
            and layout.axis == "y"
            and layout.gap == 0
            and len(children) > 1
            and not routes.modal
            and all(c._routes.single() for c in children)
        ):
            return View(routes, RowProjection(project, len(children)))
        return View(routes, project)


@dataclass(frozen=True, slots=True)
class RowProjection:
    """A gapless vertical stack with one control per child, in route order."""

    project: Callable[[Context, int, int | None], geo.Tree]
    count: int

    def __call__(self, ctx: Context) -> geo.Tree:
        return self.project(ctx, 0, None)

    def window(self, height: int, routes: Routes[object]) -> Callable[[Context], geo.Tree]:
        lookup = routes.row_lookup()

        def project(ctx: Context) -> geo.Tree:
            index = None
            if ctx.focus is not None and ctx.focus[: len(ctx.prefix)] == ctx.prefix:
                index = lookup(ctx.focus[len(ctx.prefix) :])
            first = max(0, index + 1 - height) if index is not None else 0
            rows = self.project(ctx, first, first + height)
            # Keep full selection paths for outer viewports. Nested targets
            # can reveal only part of a row, so use the original stack.
            if index is not None and rows.selected != (index - first,):
                child = self(ctx)
                return geo.Tree(
                    geo.Scroll(child, height, 0, True), None if child.selected is None else (0, *child.selected)
                )

            def batches() -> Iterator[geo.Group]:
                # Reuse the candidates and project only the omitted ranges.
                for start, stop in ((0, first), (first + height, self.count)):
                    for i in range(start, stop, 64):
                        batch = self.project(ctx, i, min(i + 64, stop))
                        assert isinstance(batch.root, geo.Group)
                        yield batch.root
                assert isinstance(rows.root, geo.Group)
                yield rows.root

            window = geo.Window(first, lambda: self(ctx), batches)
            return geo.Tree(geo.Scroll(rows, height, 0, True, window=window), None if index is None else (0, index))

        return project


def Text(value: str | Span | RichText, *parts: str | Span | RichText) -> View[Never]:
    """Wrap mixed text and spans as one continuous stream of glyphs."""
    runs = RichText(value, *parts).spans
    node = geo.Text(runs)
    return View(EMPTY, lambda _: geo.Tree(node))


def FlexibleText(content: Callable[[int], tuple[Span, ...]], natural: int) -> View[Never]:
    """Render one row from the proposed width or a nonnegative natural width."""
    if natural < 0:
        raise ValueError("negative natural width")
    node = geo.Stretch(content, natural)
    return View(EMPTY, lambda _: geo.Tree(node))
