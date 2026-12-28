"""Session-local ownership and delivery of finite jobs and persistent sources."""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass

from .command import Command
from .subscription import Subscription


@dataclass(slots=True, eq=False)
class _Owner:
    revision: object = None
    active: bool = True
    task: asyncio.Task[None] | None = None

    def stop(self) -> None:
        self.active = False
        if self.task is not None and not self.task.cancelling():
            self.task.cancel()


@dataclass(frozen=True, slots=True)
class Delivery[M]:
    value: M
    owner: _Owner
    receipt: asyncio.Future[None] | None = None
    job_key: str | None = None


class Work[M]:
    """Each queued value carries its original owner, even after key reuse."""

    def __init__(self, group: asyncio.TaskGroup, put: Callable[[Delivery[M]], None]) -> None:
        self.group = group
        self.put = put
        self.sources: dict[str, _Owner] = {}
        self.jobs: dict[str, _Owner] = {}
        self.running: set[_Owner] = set()

    def _launch(self, owner: _Owner, run: Callable[[], Awaitable[None]]) -> None:
        async def execute() -> None:
            await run()

        self.running.add(owner)
        owner.task = self.group.create_task(execute())

        def finished(_: asyncio.Task[None]) -> None:
            self.running.discard(owner)
            owner.task = None

        owner.task.add_done_callback(finished)

    def reconcile(self, subscriptions: Iterable[Subscription[M]]) -> None:
        desired: dict[str, Subscription[M]] = {}
        for source in subscriptions:
            if source.key in desired:
                raise ValueError(f"duplicate subscription key: {source.key!r}")
            desired[source.key] = source
        for key, owner in tuple(self.sources.items()):
            if key not in desired or desired[key].revision != owner.revision:
                self.sources.pop(key).stop()
        for key, source in desired.items():
            if key not in self.sources:
                self._subscribe(source)

    def _subscribe(self, source: Subscription[M]) -> None:
        owner = self.sources[source.key] = _Owner(source.revision)

        async def send(value: M) -> None:
            if not owner.active:
                raise asyncio.CancelledError
            receipt = asyncio.get_running_loop().create_future()
            self.put(Delivery(value, owner, receipt))
            await receipt

        self._launch(owner, lambda: source.run(send))

    def schedule(self, command: Command[M]) -> None:
        command.visit(self._submit)

    def _submit(self, key: str | None, start: Callable[[], Awaitable[M]] | None) -> None:
        if key is not None and key in self.jobs:
            self.jobs.pop(key).stop()
        if start is None:
            return
        owner = _Owner()
        if key is not None:
            self.jobs[key] = owner

        async def run() -> None:
            value = await start()
            if owner.active:
                self.put(Delivery(value, owner, job_key=key))

        self._launch(owner, run)

    def accept(self, event: Delivery[M]) -> bool:
        if not event.owner.active:
            return False
        if event.job_key is not None:
            self.jobs.pop(event.job_key)
        if event.receipt is not None and not event.receipt.done():
            event.receipt.set_result(None)
        return True

    def close(self) -> None:
        for owner in tuple(self.running):
            owner.stop()
