"""Pure application transitions and the two entry points for live sessions."""

import asyncio
from bisect import bisect_left
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace
from functools import cache
from itertools import islice
from weakref import ref

from ._command import Command, ScrollRequest, none
from ._events import Emit
from ._input import FocusPath, Input, Key, KeyCode, Mouse, MouseButton, Paste, normalize_key
from ._render import geometry, paint
from ._render.reuse import Entries, Measurements, Projections, Rows
from ._subscription import Subscription
from ._view import View
from ._view.core import project, routes_of, view_key
from ._view.routing import Anchor, Routes
from .layout import Proposal, Size
from .style import ColorDepth, Frame, Style, Theme


@dataclass(frozen=True, slots=True, kw_only=True)
class FullScreen:
    """Use the alternate screen, optionally reporting mouse presses."""

    mouse: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Inline:
    """Follow content height up to max_height, or reserve a fixed height."""

    height: int | None = None
    max_height: int | None = None
    keep: bool = True

    def __post_init__(self) -> None:
        if self.height is not None and self.max_height is not None:
            raise ValueError("choose height or max_height")
        if any(h is not None and h < 1 for h in (self.height, self.max_height)):
            raise ValueError("positive heights required")


@dataclass(frozen=True, slots=True)
class Done[S]:
    """End the session with this model and cancel outstanding work."""

    model: S


type Transition[S, M] = tuple[S, Command[M]] | Done[S]
type Step[S, M] = tuple[State[S, M], Command[M]] | Done[S]


@dataclass(frozen=True, slots=True)
class _Session[M]:
    view: View[M]
    history: tuple[FocusPath | None, ...]
    theme: Theme
    monochrome: bool
    anchors: tuple[Anchor, ...] = ()
    positions: tuple[geometry.Position, ...] = ()
    selection_anchor: int | None = None
    dragging: bool = False
    pans: tuple[geometry.Pan, ...] = ()


def _session[S, M](state: "State[S,M]") -> _Session[M]:
    return state._session  # pyright: ignore[reportPrivateUsage] -- session internals stay within this module


@dataclass(frozen=True, slots=True, weakref_slot=True)
class State[S, M]:
    """An immutable session snapshot. Obtain one from App.start, key or send."""

    model: S
    focus: FocusPath | None
    _session: _Session[M] = field(repr=False)
    cursor: int | None = None

    @property
    def selection(self) -> tuple[int, int] | None:
        """Half-open source offsets for the focused editor, in ascending order."""
        if (
            self.cursor is None
            or self._session.selection_anchor is None
            or self._session.selection_anchor == self.cursor
        ):
            return None
        return min(self.cursor, self._session.selection_anchor), max(self.cursor, self._session.selection_anchor)

    def focus_paths(self) -> Iterator[FocusPath]:
        """Iterate active control paths in traversal order, without building row views."""
        return routes_of(self._session.view).paths()

    def size(self, mode: Inline | FullScreen, columns: int, rows: int) -> Size:
        """Return this frame's layout size, independent of previous terminal reservations."""
        if columns < (1 if isinstance(mode, FullScreen) else 2) or rows < 1:
            raise ValueError("terminal too small")
        width = columns - 1
        if isinstance(mode, FullScreen):
            return Size(columns, rows)
        if mode.height is not None:
            return Size(width, min(rows, mode.height))
        tree = _project(self)
        return _measure_inline(tree, mode, width, rows)[0]

    def lines(self, size: Size) -> tuple[str, ...]:
        """Render visible, space-padded rows without touching the terminal."""
        return paint.plain(self.cells(size))

    def cells(self, size: Size, *, fill: bool = False) -> Frame:
        """Snapshot resolved cells without terminal escapes or color reduction."""
        return paint.snapshot(_project(self), size, self._session.theme, fill=fill)

    def focused(self, *path: str) -> "State[S,M]":
        """Move focus to an exact active path without rebuilding the view."""
        if routes_of(self._session.view).resolve(path) != path:
            paths = tuple(islice(self.focus_paths(), 6))
            sample = ", ".join(map(repr, paths[:5])) or "(none)"
            raise ValueError(f"unknown focus path: {path!r}; active paths: {sample}{', ...' if len(paths) > 5 else ''}")
        return self if path == self.focus else _move(self, path, None)

    def hit_test(self, size: Size, x: int, y: int) -> FocusPath | None:
        """Return the topmost active control that painted the cell."""
        return _hit(self, size, x, y, _measure(self, size))[0]


def _project[S, M](state: State[S, M], projections: Projections | None = None) -> geometry.Tree:
    session = _session(state)
    return project(
        session.view,
        state.focus,
        state.cursor,
        session.anchors,
        session.positions,
        session.selection_anchor,
        session.theme,
        session.pans,
        projections,
        monochrome=session.monochrome,
    )


def _anchors[S, M](state: State[S, M], view: View[M], focus: FocusPath | None) -> tuple[Anchor, ...]:
    previous = _session(state)
    routes = routes_of(view)
    if not routes.viewports:
        return ()
    candidates = previous.anchors
    if state.focus is not None and state.focus != focus:
        candidates = ((state.focus, state.cursor), *candidates)
    return routes.remember(candidates, focus)


type _Measure = Callable[[], geometry.Box]


def _measure[S, M](state: State[S, M], size: Size) -> _Measure:
    """Share geometry only for this input. Priority bindings may avoid layout entirely."""

    @cache
    def measure() -> geometry.Box:
        return paint.layout(_project(state), size)

    return measure


def _positions[S, M](
    state: State[S, M], view: View[M], path: FocusPath | None, measure: _Measure | None
) -> tuple[geometry.Position, ...]:
    session = _session(state)
    panes = routes_of(view).viewports
    if not panes:
        return ()
    positions = session.positions
    if state.focus != path or measure is not None:
        if measure is not None and routes_of(session.view).viewports:
            positions = paint.positions(measure())
        elif state.focus is not None:
            # Without a terminal width, use logical rows for keyboard navigation.
            logical = list(positions)
            for pane in routes_of(session.view).viewports:
                if not pane.contains(state.focus) or any(
                    p.depth == pane.depth and p.path == state.focus for p in positions
                ):
                    continue
                n = len(pane.prefix)
                index = pane.lookup(state.focus[n:])
                assert index is not None
                start = 0
                for pos in positions:
                    if pos.depth == pane.depth and pane.contains(pos.path):
                        old = pane.lookup(pos.path[n:])
                        assert old is not None
                        start = max(0, old - pos.row)
                        logical.remove(pos)
                        break
                row = min(pane.height - 1, max(0, index - start))
                logical.append(geometry.Position(state.focus, pane.depth, row))
            positions = tuple(logical)
    return tuple(p for p in positions if any(v.depth == p.depth and v.contains(p.path) for v in panes))


def _pan[S, M](state: State[S, M], root: geometry.Box, box: geometry.Box, delta: int) -> State[S, M]:
    session = _session(state)
    info = box.clip
    assert info is not None
    change = geometry.shift(box, delta)
    if change is None:
        return state
    pans = tuple(p for p in session.pans if p.key != change.key)
    limit = box.children[0].plan.size.height - box.plan.size.height
    if change.key[2] is not None or info.after or -box.plan.slots[0].y + delta < limit:
        pans = (*pans, change)
    return replace(state, _session=replace(session, pans=pans, positions=paint.positions(root)))


def _scroll[S, M](
    state: State[S, M], request: ScrollRequest, size: Size | None, measure: _Measure | None = None
) -> State[S, M]:
    """Resolve a request in the updated view, never against stale pre-update bounds."""
    path, by = request
    session = _session(state)
    routes = routes_of(session.view)
    panes = [p for p in routes.panes if p.prefix == path and not p.slot]
    if len(panes) != 1 or not panes[0].active:
        return state
    key = panes[0].key
    if by in ("start", "end"):
        pans = tuple(p for p in session.pans if p.key != key)
        return replace(state, _session=replace(session, pans=(*pans, geometry.Pan(key, 0 if by == "start" else None))))
    if measure is not None:
        root = measure()
    else:
        tree = _project(state)
        root = paint.layout(tree, size) if size else geometry.solve(tree.root, Proposal())
    todo = [root]
    while todo:
        box = todo.pop()
        if box.clip is not None and box.clip.key == key:
            delta = by if isinstance(by, int) else box.plan.size.height * (-1 if by == "page_up" else 1)
            return _pan(state, root, box, delta)
        todo.extend(box.children)
    return state


def _page[S, M](state: State[S, M], down: bool, measure: _Measure) -> State[S, M]:
    """Page the closest focused viewport. Never guess between unrelated panes."""
    routes = routes_of(_session(state).view)
    focus = state.focus
    active = routes.active_panes
    keys = {p.key for p in active if focus is not None and p.contains(focus)}
    if not keys and focus is None and len(active) == 1:
        keys.add(active[0].key)
    if not keys:
        return state
    root = measure()

    def visit(box: geometry.Box) -> State[S, M]:
        for child in box.children:
            moved = visit(child)
            if moved is not state:
                return moved
        if box.clip is not None and box.clip.key in keys:
            return _pan(state, root, box, box.plan.size.height * (1 if down else -1))
        return state

    return visit(root)


def _pans[M](session: _Session[M], view: View[M], reveal: FocusPath | None) -> tuple[geometry.Pan, ...]:
    """Drop removed panes and resume following only on deliberate navigation."""
    if not session.pans:
        return ()
    panes = {p.key: p for p in routes_of(view).panes}
    return tuple(
        pan
        for pan in session.pans
        if (pane := panes.get(pan.key)) is not None
        and (pan.anchor is None or pane.contains(pan.anchor.path))
        and not (reveal is not None and pane.follow and pane.contains(reveal))
    )


def _reconcile_focus[S, M](
    state: State[S, M], routes: Routes[M], requested: FocusPath | None
) -> tuple[FocusPath | None, tuple[FocusPath | None, ...]]:
    """Pop closed layers before recording the return path for newly opened layers."""
    previous = _session(state)
    old = routes_of(previous.view).modals
    new = routes.modals
    target = state.focus
    history = previous.history
    if old != new:
        common = 0
        for left, right in zip(old, new, strict=False):
            if left != right:
                break
            common += 1
        if common < len(old):
            target = history[common]
        history = history[:common]
        if common < len(new):
            history += (target,) + (None,) * (len(new) - common - 1)
            target = None
    if requested is not None and routes.contains(requested):
        target = requested
    return routes.resolve(target), history


def _reconcile_editor[S, M](
    state: State[S, M], routes: Routes[M], path: FocusPath | None
) -> tuple[int | None, int | None, bool]:
    """Keep editor offsets on surviving grapheme boundaries after a controlled update."""
    previous = _session(state)
    prior_routes = routes_of(previous.view)
    if state.cursor is None or path != state.focus or prior_routes.modals != routes.modals:
        return None, None, False
    editor = routes.editor(path)
    if editor is None or editor.stops is None:
        return None, None, False
    stops = editor.stops
    dragging = False
    if previous.dragging:
        prior = prior_routes.editor(path)
        dragging = prior is not None and prior.value == editor.value and prior.multiline == editor.multiline

    def clamp(offset: int) -> int:
        return stops[min(bisect_left(stops, offset), len(stops) - 1)]

    anchor = previous.selection_anchor
    return clamp(state.cursor), None if anchor is None else clamp(anchor), dragging


def _reconcile_scroll[S, M](
    displayed: State[S, M],
    previous: _Session[M],
    tree: View[M],
    path: FocusPath | None,
    cursor: int | None,
    requested: FocusPath | None,
    measure: _Measure | None,
) -> tuple[tuple[Anchor, ...], tuple[geometry.Position, ...], tuple[geometry.Pan, ...]]:
    """Anchor to the displayed frame and keep manual origins through modal changes."""
    moved = path != displayed.focus or cursor != displayed.cursor
    same_layers = routes_of(previous.view).modals == routes_of(tree).modals
    reveal = requested == path or (same_layers and moved)
    return (
        _anchors(displayed, tree, path),
        _positions(displayed, tree, path, measure if requested is not None or moved else None),
        _pans(previous, tree, path if reveal else None),
    )


def _move[S, M](
    state: State[S, M],
    path: FocusPath | None,
    cursor: int | None,
    measure: _Measure | None = None,
    *,
    track: bool = False,
    anchor: int | None = None,
    dragging: bool = False,
) -> State[S, M]:
    session = _session(state)
    if path != state.focus or (track and measure is not None and cursor != state.cursor):
        anchors = _anchors(state, session.view, path)
        positions = _positions(state, session.view, path, measure) if track else session.positions
        if anchors != session.anchors or positions != session.positions:
            session = replace(session, anchors=anchors, positions=positions)
    if session.pans and (path != state.focus or cursor != state.cursor):
        session = replace(session, pans=_pans(session, session.view, path))
    if anchor != session.selection_anchor or session.dragging != dragging:
        session = replace(session, selection_anchor=anchor, dragging=dragging)
    return State(state.model, path, session, cursor)


def _hit[S, M](
    state: State[S, M], size: Size, x: int, y: int, measure: _Measure
) -> tuple[FocusPath | None, int | None]:
    session = _session(state)
    if not (0 <= x < size.width and 0 <= y < size.height):
        return None, None
    path, cursor = paint.hit(measure(), size, session.theme, x, y)
    if path is None or routes_of(session.view).resolve(path) != path:
        return None, None
    return path, cursor


def state_key[S, M](state: State[S, M], key: str | KeyCode | Key) -> tuple[FocusPath | None, Emit[M] | None]:
    return view_key(_session(state).view, state.focus, key, state.cursor)


def _measure_inline(
    tree: geometry.Tree, mode: Inline, width: int, rows: int, *, reuse: geometry.Reuse | None = None
) -> tuple[Size, geometry.Box]:
    limit = min(rows, mode.max_height or rows)
    proposal = Proposal(width, limit if isinstance(tree.root, geometry.Scroll) else None)
    measured = geometry.document(tree.root, width, limit)
    if measured is None:
        measured = geometry.solve(tree.root, proposal, reuse=reuse)
    height = min(limit, max(1, measured.plan.size.height))
    return Size(width, height), measured


def inline_frame[S, M](
    state: State[S, M], mode: Inline, columns: int, rows: int, *, theme: Theme, measurements: Measurements | None = None
) -> tuple[Size, Frame]:
    """Reuse the natural layout when rendering an automatically sized inline frame."""
    tree = _project(state)
    reuse = measurements.bind(tree.root) if measurements is not None else None
    size, measured = _measure_inline(tree, mode, columns - 1, rows, reuse=reuse)
    return size, paint.snapshot(tree, size, theme, measured=measured, reuse=reuse)


def can_batch_wheel[S, M](state: State[S, M], event: Mouse) -> bool:
    """Only flat, unbound scrolls can consume a run without retargeting."""
    if event.button not in (MouseButton.WHEEL_DOWN, MouseButton.WHEEL_UP):
        return False
    routes = routes_of(_session(state).view)
    return (
        bool(routes.panes)
        and not routes.modals
        and not any(p.depth for p in routes.panes)
        and not any(b.key == event.button for b in routes.bindings)
    )


class Renderer:
    """Own the last successful frame's row measurements for one live session."""

    def __init__(self) -> None:
        self.previous: Entries = {}
        self.strips: paint.Strips = {}
        self.rows: Rows = {}
        self.palette: tuple[Theme, Style] | None = None
        self.displayed: tuple[Callable[[], object | None], Size, geometry.Box] | None = None

    def measurement[S, M](self, state: State[S, M], size: Size) -> _Measure:
        """Never reuse input geometry across resizes or state transitions."""
        if self.displayed is not None:
            previous, extent, root = self.displayed
            if previous() is state and extent == size:
                return lambda: root
        return _measure(state, size)

    def keyboard[S, M](self, app: "App[S,M]", state: State[S, M], event: Key | Paste, size: Size) -> Step[S, M]:
        measure = self.measurement(state, size)
        return app._route(state, event, size=size, measure=measure)  # pyright: ignore[reportPrivateUsage] -- live layout

    def pointer[S, M](
        self, app: "App[S,M]", state: State[S, M], event: Mouse, size: Size, steps: int = 1
    ) -> Step[S, M]:
        measure = self.measurement(state, size)
        return app._mouse(state, event, size, measure, steps)  # pyright: ignore[reportPrivateUsage] -- live layout

    def render[S, M](
        self, state: State[S, M], mode: Inline | FullScreen, columns: int, rows: int
    ) -> tuple[Size, Frame]:
        measurements = Measurements(self.previous)
        cache = None
        palette = None
        projections = None
        displayed = None
        if isinstance(mode, Inline) and mode.height is None:
            size, frame = inline_frame(
                state, mode, columns, rows, theme=_session(state).theme, measurements=measurements
            )
        else:
            size = state.size(mode, columns, rows)
            if isinstance(mode, FullScreen):
                projections = Projections(
                    self.rows if self.palette and self.palette[0] == _session(state).theme else {}
                )
            tree = _project(state, projections)
            box = paint.layout(tree, size, reuse=measurements.bind(tree.root))
            if isinstance(mode, FullScreen) and measurements.current:
                palette = (_session(state).theme, Style(background=tree.root.style.background))
                cache = paint.RowPaint(
                    self.strips if self.palette == palette else {}, {id(b) for _, b in measurements.current.values()}
                )
            frame = paint.raster(tree, box, size, _session(state).theme, fill=isinstance(mode, FullScreen), cache=cache)
            if isinstance(mode, FullScreen) and mode.mouse:
                displayed = (ref(state), size, box)
        self.rows = projections.finish(measurements.current) if projections else {}
        self.palette = palette
        self.strips = cache.current if cache else {}
        self.displayed = displayed
        self.previous = measurements.current
        return size, frame


@dataclass(frozen=True, slots=True, kw_only=True)
class App[S, M]:
    """An immutable application definition; each run starts a new session."""

    initial: S
    view: Callable[[S], View[M]]
    update: Callable[[S, M], Transition[S, M]]

    theme: Theme | Callable[[S], Theme] = field(default_factory=Theme)
    color_depth: ColorDepth | None = None

    initial_focus: FocusPath | None = None

    subscriptions: Callable[[S], Iterable[Subscription[M]]] | None = None

    def _theme(self, model: S) -> Theme:
        return self.theme(model) if callable(self.theme) else self.theme

    def snapshot(self, model: S, *, focus: FocusPath | None = None) -> State[S, M]:
        """Build a fresh state for this model and path, independent of initial_focus.

        A missing or inactive path selects the first active control, if any.
        Cursor, scroll and modal return state start empty. No work is scheduled.
        """
        tree = self.view(model)
        routes = routes_of(tree)
        return State(
            model,
            routes.resolve(focus),
            _Session(tree, (None,) * len(routes.modals), self._theme(model), self.color_depth is ColorDepth.MONO),
        )

    def start(self) -> State[S, M]:
        """Resolve initial_focus, falling back to the first control."""
        return self.snapshot(self.initial, focus=self.initial_focus)

    def send(self, state: State[S, M], msg: M, *, size: Size | None = None) -> Step[S, M]:
        """Apply one message and preserve interaction state across unrelated updates."""
        return self._send(state, msg, state, size=size)

    def _send(
        self,
        state: State[S, M],
        msg: M,
        displayed: State[S, M],
        measure: _Measure | None = None,
        size: Size | None = None,
    ) -> Step[S, M]:
        # The hit target may already own input without ever having been drawn.
        # Save it for modal return, but anchor scrolls to the pre-input frame.
        step = self.update(state.model, msg)
        if isinstance(step, Done):
            return step
        model, cmd = step
        previous = _session(state)
        # A pure scroll with the identical immutable model and input state
        # cannot invalidate the presented layout. Never compare user models.
        if (
            cmd.scroll is not None
            and cmd.focus is None
            and model is displayed.model
            and state.focus == displayed.focus
            and state.cursor == displayed.cursor
            and previous is _session(displayed)
            and not previous.dragging
        ):
            return _scroll(state, cmd.scroll, size, measure), replace(cmd, scroll=None)
        tree = self.view(model)
        routes = routes_of(tree)
        requested = cmd.focus
        if requested is not None:
            if size is not None and measure is None:
                measure = _measure(displayed, size)
            cmd = replace(cmd, focus=None)
        path, history = _reconcile_focus(state, routes, requested)
        cursor, anchor, dragging = _reconcile_editor(state, routes, path)
        anchors, positions, pans = _reconcile_scroll(displayed, previous, tree, path, cursor, requested, measure)
        session = _Session(
            view=tree,
            history=history,
            theme=self._theme(model),
            monochrome=previous.monochrome,
            anchors=anchors,
            positions=positions,
            selection_anchor=anchor,
            dragging=dragging,
            pans=pans,
        )
        result = State(model, path, session, cursor)
        if cmd.scroll is not None:
            result = _scroll(result, cmd.scroll, size)
            cmd = replace(cmd, scroll=None)
        return result, cmd

    def _route(
        self,
        state: State[S, M],
        event: Input,
        *,
        hit: FocusPath | None = None,
        size: Size | None = None,
        insertion: int | None = None,
        displayed: State[S, M] | None = None,
        measure: _Measure | None = None,
    ) -> Step[S, M]:
        view = _session(state).view

        if measure is None and size is not None:
            measure = _measure(state, size)

        def vertical(delta: int) -> int | None:
            if measure is None:
                return None
            return paint.vertical(measure(), delta, state.focus)

        path, reply = routes_of(view).dispatch(
            state.focus,
            event,
            state.cursor,
            hit=hit,
            vertical=vertical if size else None,
            insertion=insertion,
            anchor=_session(state).selection_anchor,
        )
        if reply.message is None:
            if isinstance(event, Key) and event.plain and event.value in (KeyCode.PAGE_UP, KeyCode.PAGE_DOWN):
                return _page(
                    state,
                    event.value == KeyCode.PAGE_DOWN,
                    measure or (lambda: geometry.solve(_project(state).root, Proposal())),
                ), none()
            return _move(
                displayed or state,
                path,
                reply.cursor,
                measure,
                track=True,
                anchor=reply.anchor,
                dragging=isinstance(event, Mouse) and insertion is not None,
            ), none()
        next_state = _move(state, path, reply.cursor, anchor=reply.anchor)
        return self._send(next_state, reply.message.value, displayed or state, measure, size)

    def key(self, state: State[S, M], key: str | KeyCode | Key, *, size: Size | None = None) -> Step[S, M]:
        """Supply size for measured scrolling and wrapped navigation; otherwise use logical rows."""
        return self._route(state, normalize_key(key), size=size)

    def paste(self, state: State[S, M], text: str, *, size: Size | None = None) -> Step[S, M]:
        """Deliver literal text to the focused editor as one controlled update."""
        return self._route(state, Paste(text), size=size)

    def _wheel_steps(
        self, state: State[S, M], event: Mouse, size: Size, root: geometry.Box, steps: int, info: geometry.ClipInfo
    ) -> Step[S, M]:
        """Resolve every intermediate anchor, sharing work only within this burst."""
        projections = Projections({})
        measurements = Measurements({})
        local = info.ordinal and can_batch_wheel(state, event)
        for _ in range(steps - 1):
            moved = self._wheel(state, event, size, root, 1)
            if isinstance(moved, Done) or moved[1] != none() or moved[0] is state:
                return moved
            before, after = _session(state), _session(moved[0])
            state = moved[0]
            tree = _project(state, projections)
            updated = None
            # A changed sibling origin or a different hit requires full layout.
            if (
                local
                and before.view is after.view
                and before.positions == after.positions
                and tuple(p for p in before.pans if p.key != info.key)
                == tuple(p for p in after.pans if p.key != info.key)
            ):
                updated = geometry.repan(tree.root, root, info.key, measurements.measure)
            root = updated if updated is not None else paint.layout(tree, size, reuse=measurements.measure)
        return self._wheel(state, event, size, root, 1)

    def _wheel(self, state: State[S, M], event: Mouse, size: Size, root: geometry.Box, steps: int) -> Step[S, M]:
        session = _session(state)
        routes = routes_of(session.view)
        target, boxes = paint.wheel_hit(root, size, session.theme, event.x, event.y)
        if target is not None and routes.contains(target):
            _, reply = routes.dispatch(state.focus, event, state.cursor, hit=target, anchor=session.selection_anchor)
            if reply.message is not None:
                return self._send(state, reply.message.value, state, lambda: root, size)
        delta = steps * (3 if event.button == MouseButton.WHEEL_DOWN else -3)
        for box in reversed(boxes):
            info = box.clip
            assert info is not None
            if not any(p.key == info.key for p in routes.active_panes):
                continue
            # Inside the measured slice, one shift finds the same row anchor.
            # Crossing an omitted edge needs intermediate origins for later reflow.
            top = -box.plan.slots[0].y + delta
            omitted = (info.before and top < 0) or (info.after and top >= box.children[0].plan.size.height)
            if steps > 1 and omitted and (info.ordinal or info.windowed):
                return self._wheel_steps(state, event, size, root, steps, info)
            result = _pan(state, root, box, delta)
            if result is not state:
                return result, none()
        return state, none()

    def mouse(self, state: State[S, M], event: Mouse, *, size: Size) -> Step[S, M]:
        """Hit-test a viewport-relative press. Opaque non-interactive cells block clicks."""
        return self._mouse(state, event, size, _measure(state, size))

    def _mouse(self, state: State[S, M], event: Mouse, size: Size, measure: _Measure, steps: int = 1) -> Step[S, M]:
        if event.button == MouseButton.LEFT and not event.drag and _session(state).dragging:
            state = replace(state, _session=replace(_session(state), dragging=False))
        if event.release:
            return state, none()
        if event.button in (MouseButton.WHEEL_UP, MouseButton.WHEEL_DOWN):
            return self._wheel(state, event, size, measure(), steps)
        target, insertion = _hit(state, size, event.x, event.y, measure)
        if target is None or (
            event.drag and (target != state.focus or insertion is None or not _session(state).dragging)
        ):
            return state, none()
        recipient = state if target == state.focus else state.focused(*target)
        return self._route(
            recipient,
            event,
            size=size,
            insertion=insertion if event.button == MouseButton.LEFT else None,
            displayed=state,
            measure=measure,
        )

    def run(self, mode: Inline | FullScreen) -> S:
        """Own an event loop and return the final model. Use run_async inside a loop."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RuntimeError("use await app.run_async(mode) inside a running loop")
        return asyncio.run(self.run_async(mode))

    async def run_async(self, mode: Inline | FullScreen) -> S:
        """Run on the current loop. Restore the terminal before propagating failures."""
        from ._runtime import run_session

        return await run_session(self, mode)
