"""Single-consumer event loop. All external work belongs to one task group."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractContextManager

from ._events import End, Resize
from ._terminal import session as _terminal
from ._work import Delivery, Work
from .app import App, Done, FullScreen, Inline, Renderer, State, Step
from .command import none
from .events import Input, Key, Mouse


async def drive[S, M](
    app: App[S, M],
    initial: State[S, M],
    draw: Callable[[State[S, M]], None],
    listen: Callable[[Callable[[Input | End | Resize], None]], AbstractContextManager[None]],
    mouse: Callable[[State[S, M], Mouse], Step[S, M]] | None = None,
    invalidate: Callable[[Resize], None] | None = None,
) -> S:
    queue: asyncio.Queue[Input | End | Resize | Delivery[M]] = asyncio.Queue()
    state = initial
    try:
        async with asyncio.TaskGroup() as group:
            work = Work[M](group, queue.put_nowait)
            with listen(queue.put_nowait):
                suspended = False
                draw(state)
                if app.subscriptions:
                    work.reconcile(app.subscriptions(state.model))
                while True:
                    event = await queue.get()
                    if isinstance(event, End):
                        raise event.error
                    if isinstance(event, Resize):
                        if invalidate is not None:
                            invalidate(event)
                            suspended = not event.settled
                            if not suspended:
                                draw(state)
                        continue
                    if isinstance(event, Key):
                        step = app.key(state, event)
                    elif isinstance(event, Mouse):
                        if mouse is None or suspended:
                            continue
                        step = mouse(state, event)
                    else:
                        if not work.accept(event):
                            continue
                        step = app.send(state, event.value)
                    if isinstance(step, Done):
                        draw(app.snapshot(step.model, state.focus))
                        work.close()
                        return step.model
                    state, cmd = step
                    if app.subscriptions:
                        work.reconcile(app.subscriptions(state.model))
                    work.schedule(cmd)
                    if not suspended:
                        draw(state)
    except ExceptionGroup as errors:
        if len(errors.exceptions) == 1:
            raise errors.exceptions[0] from None
        raise


async def run_session[S, M](app: App[S, M], mode: Inline | FullScreen) -> S:
    reader, writer, dimensions = _terminal.streams()
    state = app.start()
    size = state.size(mode, *dimensions)
    with _terminal.screen(
        reader,
        writer,
        size.height,
        full=isinstance(mode, FullScreen),
        keep=isinstance(mode, Inline) and mode.keep,
        color_depth=app.color_depth,
        mouse=isinstance(mode, FullScreen) and mode.mouse,
    ) as screen:
        full = isinstance(mode, FullScreen)
        renderer = Renderer(app.theme)
        automatic = mode if isinstance(mode, Inline) and mode.height is None else None
        dirty = False

        def invalidate(event: Resize) -> None:
            nonlocal dirty
            dirty = True
            if not event.settled:
                screen.suspend(_terminal.dimensions(writer).lines)

        def draw(s: State[S, M]) -> None:
            nonlocal dimensions, size, dirty
            # Sample at presentation time. A queued notification can already
            # be obsolete, and a job completion may precede that notification.
            latest = _terminal.dimensions(writer)
            dirty = dirty or latest != dimensions
            if latest.columns < (1 if full else 2) or latest.lines < 1:
                return
            size, frame = renderer.render(s, mode, *latest)
            if _terminal.dimensions(writer) != latest:
                dirty = True
                return
            screen.draw(
                frame,
                reservation=(size.height, latest.lines) if dirty else None,
                grow_limit=latest.lines if automatic is not None and not dirty else None,
            )
            dimensions = latest
            dirty = False

        def pointer(s: State[S, M], event: Mouse) -> Step[S, M]:
            if dirty or _terminal.dimensions(writer) != dimensions:
                return s, none()
            return app.mouse(s, event, size)

        return await drive(
            app,
            state,
            draw,
            lambda put: _terminal.monitor(reader, writer, dimensions, put, inline=not full),
            mouse=pointer if isinstance(mode, FullScreen) and mode.mouse else None,
            invalidate=invalidate,
        )
