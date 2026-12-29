"""Lazy descriptions of finite work. No event loop is needed to construct commands."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, Literal, Never, TypeVar

M_co = TypeVar("M_co", covariant=True)

__all__ = ["Command", "attempt", "batch", "cancel", "cancel_scope", "none", "request_focus", "request_scroll", "task"]


type ScrollRequest = tuple[tuple[str, ...], int | Literal["start", "end", "page_up", "page_down"]]

type _Operation[M] = tuple[tuple[str, ...], str | None, Callable[[], Awaitable[M]] | None]


@dataclass(frozen=True, slots=True)
class Command(Generic[M_co]):  # noqa: UP046 - explicit covariance for mixed batches
    """Deferred work and synchronous focus and scroll requests for the next view."""

    _jobs: tuple[_Operation[M_co], ...]
    focus: tuple[str, ...] | None = None
    scroll: ScrollRequest | None = None

    def map[N](self, lift: Callable[[M_co], N]) -> "Command[N]":
        """Transform each completion without executing the underlying job."""

        def mapped(job: Callable[[], Awaitable[M_co]]) -> Callable[[], Awaitable[N]]:
            async def run() -> N:
                return lift(await job())

            return run

        return Command(
            tuple((path, key, None if job is None else mapped(job)) for path, key, job in self._jobs),
            self.focus,
            self.scroll,
        )

    def scope(self, name: str) -> "Command[M_co]":
        """Prefix all work and focus paths with one nonempty owner segment."""
        if not name:
            raise ValueError("empty command scope")
        return Command(
            tuple(((name, *path), key, job) for path, key, job in self._jobs),
            None if self.focus is None else (name, *self.focus),
            None if self.scroll is None else ((name, *self.scroll[0]), self.scroll[1]),
        )

    def visit(
        self, submit: Callable[[tuple[str, ...], str | None, Callable[[], Awaitable[M_co]] | None], None]
    ) -> None:
        """Visit (owner path, key, factory). No factory cancels a key or, without a key, the subtree."""
        for path, key, job in self._jobs:
            submit(path, key, job)


def request_focus(first: str, *rest: str) -> Command[Never]:
    """Request a local path once, when the new view is ready. Last request in a batch wins."""
    path = (first, *rest)
    if not all(path):
        raise ValueError("focus segments must be nonempty")
    return Command((), path)


def request_scroll(first: str, *rest: str, by: int | Literal["start", "end", "page_up", "page_down"]) -> Command[Never]:
    """Pan a scoped viewport by terminal lines or to an edge without moving focus."""
    path = (first, *rest)
    if not all(path):
        raise ValueError("scroll segments must be nonempty")
    if isinstance(by, str) and by not in ("start", "end", "page_up", "page_down"):
        raise ValueError("invalid scroll direction")
    return Command((), scroll=(path, by))


def none() -> Command[Never]:
    """Return a command with no jobs."""
    return Command(())


def task[M](start: Callable[[], Awaitable[M]], *, key: str | None = None) -> Command[M]:
    """Call start once per execution. It must return a fresh awaitable."""
    if key == "":
        raise ValueError("empty command key")
    return Command((((), key, start),))


def cancel(key: str) -> Command[Never]:
    """Invalidate queued results and request cancellation of a named job."""
    if not key:
        raise ValueError("empty command key")
    return Command((((), key, None),))


def cancel_scope(name: str) -> Command[Never]:
    """Cancel all finite jobs owned by this child and its descendants."""
    if not name:
        raise ValueError("empty command scope")
    return Command((((name,), None, None),))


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


def batch[M = Never](*commands: Command[M]) -> Command[M]:
    """Process operations in order. Unkeyed duplicates run independently."""
    operations: list[_Operation[M]] = []
    focus: tuple[str, ...] | None = None
    scroll: ScrollRequest | None = None
    for command in commands:
        if command.scroll is not None:
            scroll = command.scroll
        if command.focus is not None:
            focus = command.focus
        command.visit(lambda path, key, job: operations.append((path, key, job)))
    return Command(tuple(operations), focus, scroll)
