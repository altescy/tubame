"""Exercise content changes independently from physical terminal resizes."""

import sys
from collections.abc import AsyncIterator

from tubame.core import App, Done, Inline, Key, Text, Transition, View, none, stream, task


async def burst() -> AsyncIterator[int]:
    for _ in range(12):
        for height in (20, 1, 4):
            yield height
    yield 3


async def load() -> int:
    return 5


def update(height: int, msg: int) -> Transition[int, int]:
    if msg == 0:
        return Done(height)
    if msg == -1:
        return height, task(load)
    if msg == -2:
        raise RuntimeError("injected failure")
    if msg == -3:
        return Done(4)
    return msg, none()


def view(height: int) -> View[int]:
    body = "日本語" * 12 if height == 99 else "\n".join(f"height {height} row {i}" for i in range(1, height + 1))
    result: View[int] = Text(body)
    for key, value in (("q", 0), ("a", 1), ("b", 20), ("c", 3), ("d", 2), ("w", 99), ("l", -1), ("f", -2), ("e", -3)):
        result = result.bind(Key(key), value)
    return result


if __name__ == "__main__":
    mode = sys.argv[1]
    app = App(
        initial=1,
        view=view,
        update=update,
        subscriptions=lambda _: (stream("burst", burst),) if mode == "burst" else (),
    )
    try:
        app.run(
            Inline(height=2 if mode == "fixed" else None, max_height=4 if mode == "cap" else None, keep=mode == "keep")
        )
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except RuntimeError as error:
        if str(error) != "injected failure":
            raise
        raise SystemExit(3) from None
