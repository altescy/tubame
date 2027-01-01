"""Explicitly stepped tests of the public application transitions."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ..core._app import App, Done, FullScreen, Inline, State, Step
from ..core._input import FocusPath, Key, KeyCode, Mouse
from ..core._subscription import Subscription, index_sources
from ..core.layout import Size

_DEFAULT_MODE = FullScreen(mouse=True)


@dataclass(eq=False, slots=True)
class _Job[M]:
    path: FocusPath
    key: str | None
    start: Callable[[], Awaitable[M]]
    running: bool = False


class Pilot[S, M]:
    """One mutable headless test session, initially 80 by 24 terminal cells.

    Input uses the application's normal transitions and current layout size.
    Jobs wait for complete or run_job. Subscriptions never run automatically.
    After Done, inspect the final state; further input raises RuntimeError.
    """

    def __init__(
        self, app: App[S, M], *, columns: int = 80, rows: int = 24, mode: Inline | FullScreen = _DEFAULT_MODE
    ) -> None:
        self._app = app
        self._mode = mode
        self._state = app.start()
        self._done = False
        self._jobs: list[_Job[M]] = []
        self._sources: dict[tuple[FocusPath, str], Subscription[M]] = {}
        self.resize(columns, rows)
        self._reconcile(self.state.model)

    @property
    def state(self) -> State[S, M]:
        """The current immutable snapshot, including the final model after Done."""
        return self._state

    @property
    def done(self) -> bool:
        """Whether the application returned Done."""
        return self._done

    @property
    def size(self) -> Size:
        """Current layout extent, including inline width and height rules."""
        return self.state.size(self._mode, self._columns, self._rows)

    def resize(self, columns: int, rows: int) -> None:
        """Set terminal dimensions in cells without sending a message."""
        self.state.size(self._mode, columns, rows)
        self._columns, self._rows = columns, rows

    @property
    def lines(self) -> tuple[str, ...]:
        """Visible space-padded rows as returned by State.lines."""
        return self.state.lines(self.size)

    def _failure(self, reason: str, lines: tuple[str, ...] | None = None) -> AssertionError:
        size = self.size
        rows = "\n".join(
            f"{i:>3} | {row.rstrip()}" for i, row in enumerate(lines if lines is not None else self.state.lines(size))
        )
        return AssertionError(
            f"{reason}\n{size.width}x{size.height} focus={self.state.focus!r} "
            f"cursor={self.state.cursor} selection={self.state.selection} done={self.done}\n{rows}"
        )

    def expect_text(self, text: str) -> None:
        """Require a visible substring, ignoring trailing spaces on each row."""
        lines = self.lines
        if text not in "\n".join(row.rstrip() for row in lines):
            raise self._failure(f"missing visible text: {text!r}", lines)

    def expect_focus(self, *path: str) -> None:
        """Require this exact focus path, or no focus when called without arguments."""
        if self.state.focus != (path or None):
            raise self._failure(f"expected focus: {path or None!r}")

    def _active(self) -> None:
        if self.done:
            raise RuntimeError("application already returned Done; start a new Pilot for another session")

    def _advance(self, step: Step[S, M]) -> None:
        if isinstance(step, Done):
            self._state = self._app.snapshot(step.model, focus=self.state.focus)
            self._done = True
            self._jobs.clear()
            self._sources.clear()
            return
        state, command = step
        self._reconcile(state.model)
        self._state = state
        command.visit(self._submit)

    def press(self, *keys: str | KeyCode | Key) -> None:
        """Press individual keys in order. Each string denotes one decoded character."""
        for key in keys:
            self._active()
            self._advance(self._app.key(self.state, key, size=self.size))

    def paste(self, text: str) -> None:
        """Deliver one literal paste, including any embedded line breaks."""
        self._active()
        self._advance(self._app.paste(self.state, text, size=self.size))

    def mouse(self, event: Mouse) -> None:
        """Send one viewport-relative mouse event, including wheel and drag input."""
        self._active()
        if not isinstance(self._mode, FullScreen) or not self._mode.mouse:
            raise RuntimeError("mouse input requires FullScreen(mouse=True)")
        self._advance(self._app.mouse(self.state, event, size=self.size))

    def click(self, x: int, y: int) -> None:
        """Press the primary button at a zero-based cell position."""
        self.mouse(Mouse(x, y))

    def send(self, message: M) -> None:
        """Send an application message directly, for example a simulated timer tick."""
        self._active()
        self._advance(self._app.send(self.state, message, size=self.size))

    @property
    def subscriptions(self) -> tuple[Subscription[M], ...]:
        """Source descriptions in desired order, retaining unchanged revisions."""
        return tuple(self._sources.values())

    def _reconcile(self, model: S) -> None:
        if self._app.subscriptions is None:
            return
        desired = index_sources(self._app.subscriptions(model))
        for address, source in desired.items():
            old = self._sources.get(address)
            if old is not None and old.revision == source.revision:
                desired[address] = old
        self._sources = desired

    @property
    def jobs(self) -> tuple[tuple[FocusPath, str | None], ...]:
        """Outstanding (owner path, key) pairs in scheduling order, including running jobs."""
        return tuple((job.path, job.key) for job in self._jobs)

    def _submit(self, path: FocusPath, key: str | None, start: Callable[[], Awaitable[M]] | None) -> None:
        if key is not None:
            self._jobs = [job for job in self._jobs if job.path != path or job.key != key]
        elif start is None:
            self._jobs = [job for job in self._jobs if job.path[: len(path)] != path]
        if start is not None:
            self._jobs.append(_Job(path, key, start))

    def _pending(self, path: FocusPath, key: str | None) -> _Job[M]:
        self._active()
        for job in self._jobs:
            if not job.running and job.path == path and job.key == key:
                return job
        raise self._failure(f"no waiting job at {(path, key)!r}; outstanding jobs: {self.jobs!r}")

    def complete(self, message: M, *, key: str | None = None, path: FocusPath = ()) -> None:
        """Replace the oldest matching waiting job with a parent message, without calling its factory."""
        self._jobs.remove(self._pending(path, key))
        self.send(message)

    async def run_job(self, *, key: str | None = None, path: FocusPath = ()) -> None:
        """Await one real job in the caller's task. Errors propagate and consume it.

        Replacing or cancelling the job during the await suppresses its result;
        the caller owns cancellation of the actual await.
        """
        job = self._pending(path, key)
        job.running = True
        try:
            value = await job.start()
        finally:
            current = job in self._jobs
            if current:
                self._jobs.remove(job)
        if current:
            self.send(value)
