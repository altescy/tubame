"""Lazy descriptions of finite work. No event loop is needed to construct commands."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, Never, TypeVar

M_co = TypeVar("M_co", covariant=True)

__all__ = ["Command", "attempt", "batch", "cancel", "none", "task"]


@dataclass(frozen=True, slots=True)
class Command(Generic[M_co]):  # noqa: UP046 - explicit covariance for mixed batches
    """A covariant description of zero or more jobs; construct with the factories below."""

    _jobs: tuple[tuple[str | None, Callable[[], Awaitable[M_co]] | None], ...]

    def map[N](self, lift: Callable[[M_co], N]) -> "Command[N]":
        """Transform each completion without executing the underlying job."""

        def mapped(job: Callable[[], Awaitable[M_co]]) -> Callable[[], Awaitable[N]]:
            async def run() -> N:
                return lift(await job())

            return run

        return Command(tuple((key, None if job is None else mapped(job)) for key, job in self._jobs))

    def schedule(self, submit: Callable[[Callable[[], Awaitable[M_co]]], None]) -> None:
        """Enumerate unkeyed jobs for simple executors."""
        if any(key is not None for key, _ in self._jobs):
            raise ValueError("keyed commands require a session")
        for _, job in self._jobs:
            if job is not None:
                submit(job)

    def visit(self, submit: Callable[[str | None, Callable[[], Awaitable[M_co]] | None], None]) -> None:
        """Visit ordered operations. A missing factory cancels the named job."""
        for key, job in self._jobs:
            submit(key, job)


def none() -> Command[Never]:
    """Return a command with no jobs."""
    return Command(())


def task[M](start: Callable[[], Awaitable[M]], *, key: str | None = None) -> Command[M]:
    """Call start once per execution. It must return a fresh awaitable."""
    if key == "":
        raise ValueError("empty command key")
    return Command(((key, start),))


def cancel(key: str) -> Command[Never]:
    """Invalidate queued results and request cancellation of a named job."""
    if not key:
        raise ValueError("empty command key")
    return Command(((key, None),))


def attempt[T, E: Exception, M](
    start: Callable[[], Awaitable[T]],
    *,
    key: str | None = None,
    catch: type[E],
    success: Callable[[T], M],
    failure: Callable[[E], M],
) -> Command[M]:
    """Convert only the specified job errors into messages; mapper errors propagate."""

    async def run() -> M:
        try:
            value = await start()
        except catch as exc:
            return failure(exc)
        return success(value)

    return task(run, key=key)


def batch[M](*commands: Command[M]) -> Command[M]:
    """Process operations in order. Unkeyed duplicates run independently."""
    operations: list[tuple[str | None, Callable[[], Awaitable[M]] | None]] = []
    for command in commands:
        command.visit(lambda key, job: operations.append((key, job)))
    return Command(tuple(operations))
