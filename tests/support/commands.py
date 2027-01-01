"""Run unkeyed jobs in isolation for command factory tests."""

import asyncio
from collections.abc import Awaitable, Callable

from tubame.core import Command


def execute[M](command: Command[M]) -> list[M]:
    async def collect() -> list[M]:
        jobs: list[Callable[[], Awaitable[M]]] = []

        def submit(path: tuple[str, ...], key: str | None, job: Callable[[], Awaitable[M]] | None) -> None:
            assert not path and key is None and job is not None
            jobs.append(job)

        command.visit(submit)
        return [await job() for job in jobs]

    return asyncio.run(collect())
