"""Declarative controls. Input bindings and geometry are built together."""

from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from typing import Generic, Never, TypeVar

from .. import layout as policies
from .._events import Emit
from .._input import FocusPath, Key, KeyCode, MouseButton, normalize_key
from .._render import geometry as geo
from .._render.cells import Line, columns, wrap
from .._render.history import History
from .._render.reuse import Projections
from ..layout import Alignment, Child, Layout, Plan, Proposal, Size
from ..style import Border, Paint, RichText, Span, Style, Theme
from .routing import EMPTY, Anchor, Context, Routes, Viewport, combine

__all__ = ["FlexibleText", "LazyVStack", "LogView", "ScrollView", "Text", "Themed", "View"]
_BORDER_STYLE = Style()
_BASE_STYLE = Style()
_DISABLED_STYLE = Style(dim=True)
_THEME = Theme()
M_co = TypeVar("M_co", covariant=True)


def segment(name: str) -> str:
    if not name:
        raise ValueError("IDs, keys and scope names must be nonempty")
    return name


def _styled(tree: geo.Tree, style: Style) -> geo.Tree:
    return replace(tree, root=replace(tree.root, style=tree.root.style.merge(style)))


@dataclass(frozen=True, slots=True, repr=False)
class View(Generic[M_co]):  # noqa: UP046 - covariance permits heterogeneous view trees
    """A value describing presentation and input. Construct via the view factories."""

    _routes: Routes[M_co]
    _project: Callable[[Context], geo.Tree]

    @property
    def has_focus_targets(self) -> bool:
        """Whether the subtree declares any active input targets, without building rows."""
        return bool(self._routes.entries)

    @property
    def is_passive(self) -> bool:
        """Whether this view has no input targets, bindings or modal capture.

        Inspect the declared routes without evaluating deferred builders.
        """
        routes = self._routes
        return not (routes.entries or routes.bindings or routes.modals)

    def map[N](self, lift: Callable[[M_co], N]) -> "View[N]":
        """Transform messages while preserving placement and focus identity."""
        return View(self._routes.map(lift), self._project)

    def bind[N](self, key: str | KeyCode | Key | MouseButton, message: N, *, priority: bool = False) -> "View[M_co|N]":
        """Bind within the active subtree. Priority bindings precede control input."""
        event = key if isinstance(key, MouseButton) else normalize_key(key)
        return View(self._routes.bind(event, message, priority), self._project)

    def scope(self, name: str) -> "View[M_co]":
        """Prefix descendant paths without changing navigation or binding order."""
        return scoped_view(self, name, group=False, modal=False)

    def disabled(self, disabled: bool = True, *, style: Style = _DISABLED_STYLE) -> "View[M_co]":
        """Dim this subtree and exclude its controls and bindings from input."""
        if not disabled:
            return self
        project = self._project

        def inactive(ctx: Context) -> Context:
            # Empty segments cannot identify active controls. Preserve hit
            # rectangles so an opaque disabled row still blocks lower layers.
            return Context(None, prefix=("", *ctx.prefix), theme=ctx.theme, monochrome=ctx.monochrome)

        routes: Routes[M_co] = Routes(modals=self._routes.modals)
        if isinstance(project, RowProjection):

            def rows(ctx: Context, start: int, stop: int | None) -> geo.Tree:
                return project.project(inactive(ctx), start, stop)

            return View(routes, replace(project, project=rows)).style(style)
        return View(routes, lambda ctx: project(inactive(ctx))).style(style)

    def _has_focus(self, ctx: Context) -> bool:
        return (
            ctx.focus is not None
            and ctx.focus[: len(ctx.prefix)] == ctx.prefix
            and self._routes.contains(ctx.focus[len(ctx.prefix) :])
        )

    def style(self, style: Style = _BASE_STYLE, *, focused: Style | None = None) -> "View[M_co]":
        """Merge base attributes, then focused attributes for an active descendant."""
        project = self._project

        def apply(ctx: Context, tree: geo.Tree) -> geo.Tree:
            if focused is not None and self._has_focus(ctx):
                return _styled(tree, style.merge(focused))
            return _styled(tree, style)

        if isinstance(project, RowProjection):

            def styled(ctx: Context, start: int, stop: int | None) -> geo.Tree:
                return apply(ctx, project.project(ctx, start, stop))

            return View(self._routes, replace(project, project=styled))
        return View(self._routes, lambda ctx: apply(ctx, project(ctx)))

    def foreground(self, color: Paint) -> "View[M_co]":
        """Set the text color or palette role for this subtree."""
        return self.style(Style(foreground=color))

    def background(self, color: Paint) -> "View[M_co]":
        """Set the background color or palette role for this subtree."""
        return self.style(Style(background=color))

    def bold(self, enabled: bool = True) -> "View[M_co]":
        """Enable bold text, or clear inherited bold with False."""
        return self.style(Style(bold=enabled))

    def dim(self, enabled: bool = True) -> "View[M_co]":
        """Dim text, or clear inherited dimming with False."""
        return self.style(Style(dim=enabled))

    def italic(self, enabled: bool = True) -> "View[M_co]":
        """Enable italics, or clear inherited italics with False."""
        return self.style(Style(italic=enabled))

    def underline(self, enabled: bool = True) -> "View[M_co]":
        """Underline text, or clear an inherited underline with False."""
        return self.style(Style(underline=enabled))

    def reverse(self, enabled: bool = True) -> "View[M_co]":
        """Reverse foreground and background, or clear inherited reversal with False."""
        return self.style(Style(reverse=enabled))

    def border(
        self,
        border: Border | None = Border.light,
        *,
        title: str = "",
        style: Style = _BORDER_STYLE,
        focused: Style | None = None,
    ) -> "View[M_co]":
        """Wrap content in a one-cell outline. Its style only affects edges and title."""
        if title and title.splitlines() != [title]:
            raise ValueError("border titles must be single-line")

        def outline(ink: Style) -> Line:
            if not title:
                return ()
            return wrap((Span(" " + title + " ", Style(bold=ink.bold is not False)),), Proposal())[0]

        label = outline(style)
        active = style.merge(focused) if focused is not None else style
        active_label = outline(active) if active.bold != style.bold else label
        inset = policies.padding(1)
        minimum = columns(label) + 4 if label else 2

        def layout(p: Proposal, children: tuple[Child, ...]) -> Plan:
            plan = inset(p, children)
            width = policies.cap(max(minimum, plan.size.width), p.width)
            return Plan(Size(width, plan.size.height), plan.slots)

        def project(path: Context) -> geo.Tree:
            highlight = focused is not None and self._has_focus(path)
            edge = geo.Outline(
                border or path.theme.symbols.panel, active_label if highlight else label, active if highlight else style
            )
            child = self._project(path)
            selected = None if child.selected is None else (0, *child.selected)
            return geo.Tree(geo.Group(layout, (child.root,), outline=edge), selected)

        return View(self._routes, project)

    def padding(self, n: int = 1) -> "View[M_co]":
        """Inset all edges by n nonnegative cells."""
        return compose(policies.padding(n), (self,))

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
        return compose(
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
        return compose(
            policies.expand(horizontal=horizontal, vertical=vertical, weight=weight, alignment=alignment), (self,)
        )


def routes_of[M](view: View[M]) -> Routes[M]:
    """Only this module unwraps a view for the session and container factories."""
    return view._routes  # pyright: ignore[reportPrivateUsage] -- package-internal access to the frozen description


def projector_of[M](view: View[M]) -> Callable[[Context], geo.Tree]:
    return view._project  # pyright: ignore[reportPrivateUsage] -- keep renderer types off the public View interface


def project[M](
    view: View[M],
    path: FocusPath | None,
    cursor: int | None = None,
    anchors: tuple[Anchor, ...] = (),
    positions: tuple[geo.Position, ...] = (),
    selection: int | None = None,
    theme: Theme = _THEME,
    pans: tuple[geo.Pan, ...] = (),
    projections: Projections | None = None,
    *,
    monochrome: bool = False,
) -> geo.Tree:
    return projector_of(view)(
        Context(
            path,
            cursor,
            anchors=anchors,
            positions=positions,
            selection=selection,
            theme=theme,
            pans=pans,
            projections=projections,
            monochrome=monochrome,
        )
    )


def view_key[M](
    view: View[M], path: FocusPath | None, key: str | KeyCode | Key, cursor: int | None = None
) -> tuple[FocusPath | None, Emit[M] | None]:
    focus, reply = routes_of(view).dispatch(path, normalize_key(key), cursor)
    return focus, reply.message


def scoped_view[M](view: View[M], name: str, *, group: bool, modal: bool) -> View[M]:
    """Prefix every descendant control path."""
    routes = routes_of(view).scope(segment(name), group=group)
    if modal:
        routes = replace(routes, modals=((name,), *routes.modals))
    rows = projector_of(view)
    if isinstance(rows, RowProjection) and not routes.modals:

        def scoped(ctx: Context, start: int, stop: int | None) -> geo.Tree:
            return rows.project(replace(ctx, prefix=(*ctx.prefix, name), slot=()), start, stop)

        return View(routes, replace(rows, project=scoped))

    def project(ctx: Context) -> geo.Tree:
        return rows(replace(ctx, prefix=(*ctx.prefix, name), slot=()))

    return View(routes, project)


def LogView(
    entries: Iterable[str | Span | RichText], *, height: int = 8, offset: int | None = None, limit: int | None = None
) -> View[Never]:
    """Snapshot finite entries and follow the last wrapped row by default.

    Height and explicit offsets count terminal lines. A positive limit keeps
    the newest entries before measurement. Only entries intersecting the
    viewport are rendered; the retained history determines its full extent.
    """
    if limit is not None and limit < 1:
        raise ValueError("expected positive history limit")
    if height < 1 or (offset is not None and offset < 0):
        raise ValueError("expected positive height and nonnegative offset")
    history = History.build(tuple(entries if limit is None else deque(entries, maxlen=limit)))
    pane = Viewport(EMPTY.row_lookup(), height=height, offset=offset, follow=False)

    def project(ctx: Context) -> geo.Tree:
        key: geo.PaneKey = (ctx.prefix, ctx.slot, offset)
        manual = next((p for p in ctx.pans if p.key == key), None)
        return geo.Tree(
            geo.Scroll(history, height, manual.offset if manual else offset, False, pane=None if ctx.disabled else key)
        )

    return View(replace(EMPTY, panes=(pane,)), project)


def ScrollView[M](content: View[M], *, height: int, offset: int | None = 0, follow_focus: bool = True) -> View[M]:
    """Clip a vertical viewport and optionally reveal its active descendant."""
    if height < 1 or (offset is not None and offset < 0):
        raise ValueError("expected positive height and nonnegative offset")

    routes = routes_of(content)
    rows = projector_of(content)

    def full(ctx: Context) -> geo.Tree:
        child = rows(ctx)
        node = geo.Scroll(child, height, offset, follow_focus)
        return geo.Tree(node, None if child.selected is None else (0, *child.selected))

    lookup = routes.row_lookup()
    pane = Viewport(lookup, height=height, offset=offset, follow=follow_focus, active=not routes.modals)
    panes = (*(replace(child.inside(-1), depth=child.depth + 1) for child in routes.panes), pane)
    automatic = follow_focus and offset == 0 and bool(routes.entries)
    render = (
        rows.window(height, lookup)
        if follow_focus and offset == 0 and isinstance(rows, RowProjection) and rows.count > height
        else full
    )
    if automatic:
        nested = tuple(replace(v, depth=v.depth + 1) for v in routes.viewports)
        routes = replace(routes, viewports=(*nested, pane))
    routes = replace(routes, panes=panes)

    def project(ctx: Context) -> geo.Tree:
        key: geo.PaneKey = (ctx.prefix, ctx.slot, offset)
        manual = next((p for p in ctx.pans if p.key == key), None)
        local = replace(ctx, slot=(*ctx.slot, -1), manual=manual)
        inactive = False
        previous = None
        if automatic:
            scoped = Viewport(lookup, ctx.prefix)
            previous = next((p for p in ctx.positions if p.depth == ctx.depth and scoped.contains(p.path)), None)
            if manual is not None:
                previous = manual.anchor
            local = replace(local, depth=ctx.depth + 1, previous=previous)
            if ctx.reveal is None or not scoped.contains(ctx.reveal):
                for path, cursor in ctx.anchors:
                    if scoped.contains(path):
                        local = replace(local, anchor=path, cursor=cursor)
                        inactive = True
                        break

        def place(tree: geo.Tree) -> geo.Scroll:
            assert isinstance(tree.root, geo.Scroll)
            node = replace(
                tree.root,
                height=height,
                depth=ctx.depth if automatic else None,
                position=previous,
                pane=None if ctx.disabled else key,
            )
            if manual is not None:
                return replace(node, follow=False, offset=manual.offset, manual=True)
            return node

        if isinstance(rows, RowProjection) and not routes.modals:
            # Headless and inline draws have no preceding session generation.
            # Keep overlapping probes local to this projection in those modes.
            if local.projections is None:
                local = replace(local, projections=Projections({}))
            # Only a direct target has a known selection path before its row
            # is built. A composite row can contain a nested focus target.
            target = local.reveal
            index = None
            if (
                rows.direct
                and not inactive
                and manual is None
                and target is not None
                and target[: len(ctx.prefix)] == ctx.prefix
            ):
                index = lookup(target[len(ctx.prefix) :])
            selected = None if index is None else (0, index)
            if rows.direct and automatic:

                def materialize(limit: int) -> geo.Scroll:
                    assert isinstance(rows, RowProjection)
                    candidate = rows.window(limit, lookup)(local) if rows.count > limit else full(local)
                    return place(candidate)

                return geo.Tree(geo.Scroll(geo.DeferredRows(materialize), height, 0, True), selected)

            independent = not follow_focus and offset == 0 and (manual is None or manual.offset is not None)
            if not routes.entries or (rows.direct and independent):
                project_rows = rows.project

                def create(start: int, stop: int) -> geo.Group:
                    group = project_rows(local, start, stop).root
                    assert isinstance(group, geo.Group)
                    return group

                lazy = geo.Lazy(
                    rows.count, create, manual.index if manual else 0, keyed=bool(routes.entries), selected=index
                )
                return geo.Tree(
                    geo.Scroll(
                        geo.Tree(create(0, 0)),
                        height,
                        manual.offset if manual else offset,
                        False,
                        pane=None if ctx.disabled else key,
                        lazy=lazy,
                    ),
                    selected,
                )

        tree = render(local)
        return geo.Tree(place(tree), None if inactive or manual is not None else tree.selected)

    return View(routes, project)


def compose[M](layout: Layout, children: tuple[View[M], ...]) -> View[M]:
    routes = combine(tuple(routes_of(child) for child in children))

    def project(ctx: Context, start: int = 0, stop: int | None = None) -> geo.Tree:
        if routes.panes and len(children) > 1:
            trees = tuple(
                projector_of(c)(replace(ctx, slot=(*ctx.slot, i)) if routes_of(c).panes else ctx)
                for i, c in enumerate(children[start:stop], start)
            )
        else:
            trees = tuple(projector_of(c)(ctx) for c in children[start:stop])
        selected = next(((i, *t.selected) for i, t in enumerate(trees) if t.selected is not None), None)
        return geo.Tree(geo.Group(layout, tuple(t.root for t in trees)), selected)

    if (
        type(layout) is policies.Stack
        and layout.axis == "y"
        and layout.gap == 0
        and len(children) > 1
        and not routes.modals
        and all(routes_of(c).single() for c in children)
    ):
        return View(routes, RowProjection(project, len(children)))
    return View(routes, project)


@dataclass(frozen=True, slots=True)
class RowProjection:
    """A gapless vertical stack of passive rows or one control per child in route order."""

    project: Callable[[Context, int, int | None], geo.Tree]
    count: int
    direct: bool = False

    def __call__(self, ctx: Context) -> geo.Tree:
        return self.project(ctx, 0, None)

    def window(self, height: int, lookup: Callable[[FocusPath], int | None]) -> Callable[[Context], geo.Tree]:

        def project(ctx: Context) -> geo.Tree:
            index = None
            target = ctx.reveal
            if target is not None and target[: len(ctx.prefix)] == ctx.prefix:
                index = lookup(target[len(ctx.prefix) :])
            first = max(0, index + 1 - height) if index is not None else 0
            stop = first + height
            offset: int | None = 0
            # A manual clip may be far from the active row. Project around
            # the measured top instead, keeping focus decoration independent.
            manual = ctx.manual
            if manual is not None and ctx.previous is None:
                index = None
                first = self.count - height if manual.offset is None else 0
                stop = first + height
            elif manual is not None and ctx.previous is not None:
                old = lookup(ctx.previous.path[len(ctx.prefix) :])
                if old is not None:
                    index = None
                    first = max(0, old - max(0, ctx.previous.row))
                    stop = min(self.count, old + height + max(0, -ctx.previous.row))
                    if stop == self.count:
                        first = min(first, self.count - height)
            elif index is not None and ctx.previous is not None:
                old = lookup(ctx.previous.path[len(ctx.prefix) :])
                if old is not None and old >= index + height:
                    # Jumping up over a full window pins the new row to its top.
                    first = index
                    stop = index + height
                    offset = None
                elif old is not None and old >= first:
                    stop = min(self.count, max(index + 1, old + height - ctx.previous.row))
            rows = self.project(ctx, first, stop)
            # Keep full selection paths for outer viewports. Nested targets
            # can reveal only part of a row, so use the original stack.
            if index is not None and rows.selected != (index - first,):
                child = self(ctx)
                return geo.Tree(
                    geo.Scroll(child, height, 0, True), None if child.selected is None else (0, *child.selected)
                )

            def batches() -> Iterator[geo.Group]:
                # Reuse the candidates and project only the omitted ranges.
                for start, end in ((0, first), (stop, self.count)):
                    for i in range(start, end, 64):
                        batch = self.project(ctx, i, min(i + 64, end))
                        assert isinstance(batch.root, geo.Group)
                        yield batch.root
                assert isinstance(rows.root, geo.Group)
                yield rows.root

            window = geo.Window(first, lambda: self(ctx), batches, stop >= self.count)
            return geo.Tree(
                geo.Scroll(rows, height, offset, True, window=window), None if index is None else (0, index)
            )

        return project


def LazyVStack(count: int, *, content: Callable[[int], View[Never]]) -> View[Never]:
    """Build passive, zero-based rows on demand under a vertical ScrollView."""
    if count < 0:
        raise ValueError("negative row count")
    layout = policies.Stack("y")
    token = object()

    def project(ctx: Context, start: int, stop: int | None) -> geo.Tree:
        children: list[geo.Element] = []
        for index in range(start, count if stop is None else min(count, stop)):
            cache = ctx.projections
            if cache is not None:
                key = (token, ctx.prefix, index, False, ctx.monochrome)
                cached = cache.lookup(key)
                if cached is not None:
                    children.append(cached)
                    cache.record(key, cached)
                    continue
            row = content(index)
            if not row.is_passive or routes_of(row).panes:
                raise ValueError("LazyVStack requires passive rows without scroll panes")
            root = projector_of(row)(ctx).root
            if isinstance(root, geo.Group):
                root = replace(root, ordinal=index)
            if cache is not None:
                cache.record((token, ctx.prefix, index, False, ctx.monochrome), root)
            children.append(root)
        return geo.Tree(geo.Group(layout, tuple(children)))

    return View(EMPTY, RowProjection(project, count))


def Themed(content: Callable[[Theme], View[Never]]) -> View[Never]:
    """Build passive content from the current immutable theme during projection.

    Keep controls in the enclosing view so routes are known before measurement.
    """

    def project(ctx: Context) -> geo.Tree:
        body = content(ctx.theme)
        if not body.is_passive:
            raise ValueError("Themed requires passive content")
        return projector_of(body)(ctx)

    return View(EMPTY, project)


def Text(value: str | Span | RichText, *parts: str | Span | RichText) -> View[Never]:
    """Wrap mixed text and spans as one continuous stream of glyphs."""
    runs = RichText(value, *parts).spans
    node = geo.Text(runs)
    return View(EMPTY, lambda _: geo.Tree(node))


def FlexibleText(content: Callable[[int], tuple[Span, ...]], *, natural_width: int) -> View[Never]:
    """Render one row from the proposed width or a nonnegative natural width."""
    if natural_width < 0:
        raise ValueError("negative natural width")
    node = geo.Stretch(content, natural_width)
    return View(EMPTY, lambda _: geo.Tree(node))
