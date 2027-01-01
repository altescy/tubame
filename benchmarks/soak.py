"""Track live Python allocations during a long walk through a lazy viewport."""

import gc
import tracemalloc
from typing import Never

from tubame.core import App, Done, FullScreen, LazyVStack, Mouse, MouseButton, ScrollView, Text, View
from tubame.core._app import Renderer

from .cases import Config
from .measure import metadata


def soak(config: Config, steps: int) -> dict[str, object]:
    if len(str(config.items)) > config.width or config.items < config.height + 3 or steps < 1:
        raise ValueError("expected at least one full scroll step")
    if tracemalloc.is_tracing():
        raise RuntimeError("disable existing tracemalloc instrumentation")
    calls = 0

    def row(index: int) -> View[Never]:
        nonlocal calls
        calls += 1
        return Text(str(index)).expand()

    view = ScrollView(LazyVStack(config.items, content=row), height=config.height)
    app = App[int, Never](initial=0, view=lambda _: view, update=lambda n, _: Done(n))
    renderer = Renderer()
    mode = FullScreen(mouse=True)
    state = app.start()
    size, _ = renderer.render(state, mode, config.width, config.height)
    samples: list[dict[str, int]] = []
    direction = 1
    top = 0
    tracemalloc.start()
    try:
        for i in range(1, steps + 1):
            if not 0 <= top + direction * 3 <= config.items - config.height:
                direction = -direction
            event = Mouse(1, 1, MouseButton.WHEEL_DOWN if direction == 1 else MouseButton.WHEEL_UP)
            step = renderer.pointer(app, state, event, size)
            assert not isinstance(step, Done)
            state = step[0]
            top += direction * 3
            _, frame = renderer.render(state, mode, config.width, config.height)
            if i % max(1, steps // 10) == 0 or i == steps:
                if "".join(c.text for c in frame[0]).strip() != str(top):
                    raise ValueError("unexpected scroll position")
                gc.collect()
                live, peak = tracemalloc.get_traced_memory()
                samples.append(
                    {
                        "steps": i,
                        "live_bytes": live,
                        "peak_bytes": peak,
                        "entries": len(renderer.previous),
                        "calls": calls,
                    }
                )
    finally:
        tracemalloc.stop()
    data = metadata(config)
    data.update(schema=4, checkpoints=samples)
    return data
