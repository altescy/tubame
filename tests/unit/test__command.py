import asyncio
from collections.abc import Awaitable, Callable
from typing import Never, assert_type

import pytest

from tubame import Command, attempt, batch, cancel, cancel_scope, none, request_focus, task


def execute[M](command: Command[M]) -> list[M]:
    async def collect() -> list[M]:
        jobs: list[Callable[[], Awaitable[M]]] = []

        def submit(path: tuple[str, ...], key: str | None, job: Callable[[], Awaitable[M]] | None) -> None:
            assert not path and key is None and job is not None
            jobs.append(job)

        command.visit(submit)
        return [await job() for job in jobs]

    return asyncio.run(collect())


def test_lazy_repeatable_and_composable() -> None:
    log: list[str] = []

    async def value() -> int:
        log.append("ran")
        return 1

    a = task(value)
    assert_type(none(), Command[Never])
    mixed = batch(none(), a, a.map(str), a)
    assert_type(mixed, Command[int | str])
    assert not log
    assert execute(mixed) == [1, "1", 1]
    assert log == ["ran"] * 3
    assert execute(a.map(lambda x: x)) == execute(a)
    assert execute(a.map(lambda x: x + 1).map(str)) == execute(a.map(lambda x: str(x + 1)))


def test_error_boundary() -> None:
    async def fail() -> int:
        raise OSError("offline")

    async def succeed() -> int:
        return 1

    def broken(_: int) -> int:
        raise OSError("mapping failed")

    assert execute(attempt(fail, catch=OSError, success=str, failure=str)) == ["offline"]
    with pytest.raises(OSError, match="offline"):
        execute(attempt(fail, catch=TimeoutError, success=str, failure=str))
    with pytest.raises(OSError, match="mapping failed"):
        execute(attempt(succeed, catch=OSError, success=broken, failure=lambda _: 0))


def test_keyed_operations() -> None:
    async def read() -> int:
        return 4

    cmd = batch(attempt(read, catch=ValueError, success=str, failure=str, key="load"), cancel("load")).map(str.upper)
    actions: list[tuple[str | None, bool]] = []
    cmd.visit(lambda path, key, start: actions.append((key, start is None)))
    assert actions == [("load", False), ("load", True)]
    with pytest.raises(ValueError):
        cancel("")
    with pytest.raises(ValueError):
        task(read, key="")


def test_scope_is_structural_and_preserves_mapping() -> None:
    async def load() -> int:
        return 1

    child = batch(task(load, key="k"), cancel("k"), cancel_scope("inner"))
    command = child.scope("b").map(str).scope("a")
    assert_type(command, Command[str])
    ops: list[tuple[tuple[str, ...], str | None, bool]] = []
    command.visit(lambda path, key, job: ops.append((path, key, job is None)))
    assert ops == [(("a", "b"), "k", False), (("a", "b"), "k", True), (("a", "b", "inner"), None, True)]
    with pytest.raises(ValueError):
        none().scope("")
    with pytest.raises(ValueError):
        cancel_scope("")


def test_focus_is_scoped_without_scheduling_work() -> None:
    focus = request_focus("list", "b")
    assert_type(focus, Command[Never])
    combined = batch(request_focus("a"), focus.scope("right"), cancel("load")).map(str).scope("host")
    assert combined.focus == ("host", "right", "list", "b")
    assert execute(focus) == []
    with pytest.raises(ValueError):
        request_focus("a", "")


def test_scroll_request_composition() -> None:
    from tubame import request_scroll

    local = request_scroll("doc", by=3)
    assert_type(local, Command[Never])
    nested = local.map(str).scope("child")
    cmd = batch(request_scroll("old", by="end"), nested)
    assert cmd.scroll == (("child", "doc"), 3)
    assert not execute(cmd)
    with pytest.raises(ValueError, match="nonempty"):
        request_scroll("", by=1)
