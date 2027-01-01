from tubame.core import Pressable, Text

"""One typed conversion for child input, work and sources."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Never, assert_type

import pytest

from tubame.core import (
    App,
    Command,
    Done,
    Scope,
    Subscription,
    View,
    batch,
    cancel,
    request_focus,
    request_scroll,
    stream,
    task,
)


def test_scope_requires_one_nonempty_segment() -> None:
    with pytest.raises(ValueError, match="empty"):
        Scope[int, str]("", str)


def test_nested_identity_and_lift_order() -> None:
    def label(n: int) -> str:
        return f"row {n}"

    inner = Scope("a/b", label)
    outer = Scope("outer", str.upper)
    assert_type(inner, Scope[int, str])
    button = outer(inner(Pressable("go", Text("Go"), on_press=3)))
    assert_type(button, View[str])
    app = App[str, str](initial="", view=lambda _: button, update=lambda _, msg: Done(msg))
    state = app.start()
    assert state.focus == ("outer", "a/b", "go")
    assert app.key(state, "\r") == Done("ROW 3")
    command = outer(inner(batch(request_focus("go"), request_scroll("list", by=-2))))
    assert command.focus == state.focus
    assert command.scroll == (("outer", "a/b", "list"), -2)


def test_finite_jobs_and_cancellation_preserve_order_and_laziness() -> None:
    log: list[int] = []

    def lift(value: int) -> str:
        log.append(value)
        return str(value)

    async def value() -> int:
        log.append(0)
        return 7

    child = Scope("pane", lift)
    assert_type(child.cancel_jobs(), Command[Never])
    work = child(batch(cancel("load"), task(value, key="load"), task(value)))
    assert_type(work, Command[str])
    paths: list[tuple[tuple[str, ...], str | None, bool]] = []
    jobs: list[Callable[[], Awaitable[str]]] = []

    def collect(path: tuple[str, ...], key: str | None, start: Callable[[], Awaitable[str]] | None) -> None:
        paths.append((path, key, start is not None))
        if start:
            jobs.append(start)

    batch(child.cancel_jobs(), work).scope("screen").visit(collect)
    assert paths == [
        (("screen", "pane"), key, starts)
        for key, starts in ((None, False), ("load", False), ("load", True), (None, True))
    ]
    assert not log
    assert asyncio.run(_run(jobs[0])) == "7"
    assert log == [0, 7]


async def _run(job: Callable[[], Awaitable[str]]) -> str:
    return await job()


def test_subscription_collection_keeps_revisions_and_defers_delivery() -> None:
    seen: list[str] = []

    async def values() -> AsyncIterator[int]:
        seen.append("started")
        yield 42

    async def receive(msg: str) -> None:
        seen.append(msg)

    child = Scope[int, str]("editor", str)
    first = stream("feed", values, revision=3).scope("preview")
    second = stream("tick", values)
    assert_type(child(first), Subscription[str])
    sources = child.subscriptions(iter((first, second)))
    assert_type(sources, tuple[Subscription[str], ...])
    assert [s.key for s in sources] == ["feed", "tick"]
    assert [s.path for s in sources] == [("editor", "preview"), ("editor",)]
    assert sources[0].revision == first.revision and sources[1].revision == second.revision
    assert not seen
    asyncio.run(sources[0].run(receive))
    assert seen == ["started", "42"]
