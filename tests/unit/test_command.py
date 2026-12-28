import asyncio
from collections.abc import Awaitable, Callable
from typing import Never, assert_type

import pytest

from tubame import Command, attempt, batch, cancel, none, task


def execute[M](command: Command[M]) -> list[M]:
    async def collect() -> list[M]:
        jobs: list[Callable[[], Awaitable[M]]] = []
        command.schedule(jobs.append)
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
    cmd.visit(lambda key, start: actions.append((key, start is None)))
    assert actions == [("load", False), ("load", True)]
    with pytest.raises(ValueError):
        execute(cmd)
    with pytest.raises(ValueError):
        cancel("")
    with pytest.raises(ValueError):
        task(read, key="")
