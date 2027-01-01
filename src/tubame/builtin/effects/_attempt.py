"""Map expected failures to messages at the task boundary."""

from collections.abc import Awaitable, Callable

from tubame.core import Command, task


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
