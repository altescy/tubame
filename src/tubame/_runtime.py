"""Single-consumer event loop. All external work belongs to one task group."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import replace

from ._app import App, Done, FullScreen, Inline, Renderer, State, Step, can_batch_wheel
from ._command import none
from ._events import End, Resize
from ._input import Input, Key, Mouse, Paste
from ._terminal import session as _terminal
from ._work import Delivery, Work
from .layout import Size


async def drive[S, M](
    app: App[S, M],
    initial: State[S, M],
    draw: Callable[[State[S, M]], None],
    listen: Callable[[Callable[[Input | End | Resize], None]], AbstractContextManager[None]],
    mouse: Callable[[State[S, M], Mouse, int], Step[S, M]] | None = None,
    invalidate: Callable[[Resize], None] | None = None,
    viewport: Callable[[], Size | None] | None = None,
    renderer: Renderer | None = None,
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
                pending: Input | End | Resize | Delivery[M] | None = None
                while True:
                    event = pending if pending is not None else await queue.get()
                    pending = None
                    if isinstance(event, End):
                        raise event.error
                    if isinstance(event, Resize):
                        if invalidate is not None:
                            invalidate(event)
                            suspended = not event.settled
                            if not suspended:
                                draw(state)
                        continue
                    if isinstance(event, (Key, Paste)):
                        size = viewport() if viewport and not suspended else None
                        if renderer is not None and size is not None:
                            step = renderer.keyboard(app, state, event, size)
                        elif isinstance(event, Key):
                            step = app.key(state, event, size=size)
                        else:
                            step = app.paste(state, event.text, size=size)
                    elif isinstance(event, Mouse):
                        if mouse is None or suspended:
                            continue
                        steps = 1
                        if not queue.empty() and app.subscriptions is None and can_batch_wheel(state, event):
                            # No debounce: combine only already buffered identical steps.
                            while steps < 6 and not queue.empty():
                                other = queue.get_nowait()
                                if not isinstance(other, Mouse) or other != event:
                                    pending = other
                                    break
                                steps += 1
                        step = mouse(state, event, steps)
                        if not isinstance(step, Done) and step[0] is state and step[1] == none():
                            continue
                    else:
                        if not work.accept(event):
                            continue
                        step = app.send(state, event.value, size=viewport() if viewport and not suspended else None)
                    if isinstance(step, Done):
                        draw(app.snapshot(step.model, focus=state.focus))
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
    app = replace(app, color_depth=_terminal.resolve_color_depth(app.color_depth))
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
        renderer = Renderer()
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

        def pointer(s: State[S, M], event: Mouse, steps: int) -> Step[S, M]:
            if dirty or _terminal.dimensions(writer) != dimensions:
                return s, none()
            return renderer.pointer(app, s, event, size, steps)

        return await drive(
            app,
            state,
            draw,
            lambda put: _terminal.monitor(reader, writer, dimensions, put, inline=not full),
            mouse=pointer if isinstance(mode, FullScreen) and mode.mouse else None,
            invalidate=invalidate,
            viewport=lambda: None if dirty else size,
            renderer=renderer,
        )
