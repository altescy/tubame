"""Pure application transitions and the two entry points for live sessions."""

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace

from ._events import Emit, Path
from ._render import geometry, paint
from ._render.reuse import Entries, Measurements
from .command import Command, none
from .events import Input, Key, Mouse, MouseButton
from .layout import Proposal, Size
from .style import ColorDepth, Frame, Theme
from .subscription import Subscription
from .view import View


@dataclass(frozen=True, slots=True)
class FullScreen:
    """Use the alternate screen, optionally reporting mouse presses."""

    mouse: bool = False


@dataclass(frozen=True, slots=True)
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
class State[S, M]:
    """An immutable session snapshot. Obtain one from App.start, key or send."""

    model: S
    focus: Path | None
    view: View[M] = field(repr=False)

    _theme: Theme = field(default_factory=Theme)
    cursor: int | None = None
    saved_focus: Path | None = field(default=None, repr=False)

    def size(self, mode: Inline | FullScreen, columns: int, rows: int) -> Size:
        """Return this frame's layout size, independent of previous terminal reservations."""
        if columns < (1 if isinstance(mode, FullScreen) else 2) or rows < 1:
            raise ValueError("terminal too small")
        width = columns - 1
        if isinstance(mode, FullScreen):
            return Size(columns, rows)
        if mode.height is not None:
            return Size(width, min(rows, mode.height))
        tree = self.view.project(self.focus, self.cursor)
        return _measure_inline(tree, mode, width, rows)[0]

    def lines(self, size: Size) -> tuple[str, ...]:
        """Render visible, space-padded rows without touching the terminal."""
        return paint.plain(self.cells(size))

    def cells(self, size: Size, *, fill: bool = False) -> Frame:
        """Snapshot resolved cells without terminal escapes or color reduction."""
        return paint.snapshot(self.view.project(self.focus, self.cursor), size, self._theme, fill=fill)

    def focused(self, *path: str) -> "State[S,M]":
        """Move focus to an exact active path without rebuilding the view."""
        if self.view.resolve(path) != path:
            raise ValueError("unknown focus path")
        return replace(self, focus=path, cursor=self.cursor if path == self.focus else None)

    def hit_test(self, size: Size, x: int, y: int) -> Path | None:
        """Return the topmost active control that painted the cell."""
        path = paint.hit(self.view.project(self.focus, self.cursor), size, self._theme, x, y)
        return path if path is not None and self.view.resolve(path) == path else None

    def dispatch(self, key: str | Key) -> tuple[Path | None, Emit[M] | None]:
        focus, reply = self.view.route(self.focus, Key(key) if isinstance(key, str) else key, self.cursor)
        return focus, reply.message


def _measure_inline(
    tree: geometry.Tree, mode: Inline, width: int, rows: int, *, reuse: geometry.Reuse | None = None
) -> tuple[Size, geometry.Box]:
    measured = geometry.solve(tree.root, Proposal(width), reuse=reuse)
    height = min(rows, mode.max_height or rows, max(1, measured.plan.size.height))
    return Size(width, height), measured


def inline_frame[S, M](
    state: State[S, M], mode: Inline, columns: int, rows: int, *, theme: Theme, reuse: geometry.Reuse | None = None
) -> tuple[Size, Frame]:
    """Reuse the natural layout when rendering an automatically sized inline frame."""
    tree = state.view.project(state.focus, state.cursor)
    size, measured = _measure_inline(tree, mode, columns - 1, rows, reuse=reuse)
    return size, paint.snapshot(tree, size, theme, measured=measured, reuse=reuse)


class Renderer:
    """Own the last successful frame's row measurements for one live session."""

    def __init__(self, theme: Theme) -> None:
        self.theme = theme
        self.previous: Entries = {}

    def render[S, M](
        self, state: State[S, M], mode: Inline | FullScreen, columns: int, rows: int
    ) -> tuple[Size, Frame]:
        measurements = Measurements(self.previous)
        if isinstance(mode, Inline) and mode.height is None:
            size, frame = inline_frame(state, mode, columns, rows, theme=self.theme, reuse=measurements.measure)
        else:
            size = state.size(mode, columns, rows)
            tree = state.view.project(state.focus, state.cursor)
            frame = paint.snapshot(
                tree, size, self.theme, fill=isinstance(mode, FullScreen), reuse=measurements.measure
            )
        self.previous = measurements.current
        return size, frame


@dataclass(frozen=True, slots=True, kw_only=True)
class App[S, M]:
    """An immutable application definition; each run starts a new session."""

    initial: S
    view: Callable[[S], View[M]]
    update: Callable[[S, M], Transition[S, M]]

    theme: Theme = field(default_factory=Theme)
    color_depth: ColorDepth | None = None

    focus: Callable[[S], Path | None] | None = None

    subscriptions: Callable[[S], Iterable[Subscription[M]]] | None = None

    def snapshot(self, model: S, focus: Path | None) -> State[S, M]:
        tree = self.view(model)
        return State(model, tree.resolve(focus), tree, self.theme)

    def start(self) -> State[S, M]:
        """Resolve the initial model's focus request, falling back to the first control."""
        return self.snapshot(self.initial, self.focus(self.initial) if self.focus else None)

    def send(self, state: State[S, M], msg: M) -> Step[S, M]:
        """Apply one message and preserve interaction state across unrelated updates."""
        step = self.update(state.model, msg)
        if isinstance(step, Done):
            return step
        model, cmd = step
        target = state.focus
        tree = self.view(model)
        saved = state.saved_focus
        if tree.modal and not state.view.modal:
            saved = target
        elif state.view.modal and not tree.modal:
            target, saved = saved, None
        if self.focus:
            requested = self.focus(model)
            if requested is not None and requested != self.focus(state.model):
                target = requested
        path = tree.resolve(target)
        return State(model, path, tree, self.theme, state.cursor if path == state.focus else None, saved), cmd

    def _route(self, state: State[S, M], event: Input, *, hit: Path | None = None) -> Step[S, M]:
        path, reply = state.view.route(state.focus, event, state.cursor, hit=hit)
        next_state = replace(state, focus=path, cursor=reply.cursor)
        return (next_state, none()) if reply.message is None else self.send(next_state, reply.message.value)

    def key(self, state: State[S, M], key: str | Key) -> Step[S, M]:
        """Dispatch a typed key or a single decoded character."""
        return self._route(state, Key(key) if isinstance(key, str) else key)

    def mouse(self, state: State[S, M], event: Mouse, size: Size) -> Step[S, M]:
        """Hit-test a viewport-relative press. Opaque non-interactive cells block clicks."""
        target = state.hit_test(size, event.x, event.y)
        if target is None:
            return state, none()
        if event.button in (MouseButton.WHEEL_UP, MouseButton.WHEEL_DOWN) and state.focus is not None:
            return self._route(state, event, hit=target)
        if target != state.focus:
            state = state.focused(*target)
        return self._route(state, event)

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
