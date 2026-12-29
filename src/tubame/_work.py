"""Session-local ownership and delivery of finite jobs and persistent sources."""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass

from ._command import Command
from ._subscription import Subscription, index_sources, run_source


@dataclass(slots=True, eq=False)
class _Owner:
    revision: object = None
    active: bool = True
    task: asyncio.Task[None] | None = None
    closing: bool = False

    def begin_close(self) -> None:
        self.closing = True

    def stop(self) -> None:
        if not self.active:
            return
        self.active = False
        if not self.closing and self.task is not None and not self.task.cancelling():
            self.task.cancel()


type _Address = tuple[tuple[str, ...], str | _Owner]
type _Source = tuple[tuple[str, ...], str]


@dataclass(frozen=True, slots=True)
class Delivery[M]:
    value: M
    owner: _Owner
    receipt: asyncio.Future[None] | None = None
    job_key: _Address | None = None


class Work[M]:
    """Each queued value carries its original owner, even after key reuse."""

    def __init__(self, group: asyncio.TaskGroup, put: Callable[[Delivery[M]], None]) -> None:
        self.group = group
        self.put = put
        self.sources: dict[_Source, _Owner] = {}
        self.jobs: dict[_Address, _Owner] = {}
        self.running: set[_Owner] = set()

    def _launch(self, owner: _Owner, run: Callable[[], Awaitable[None]]) -> None:
        async def execute() -> None:
            await run()

        async def supervise() -> None:
            if not owner.active:
                return
            # The group may abort while an earlier stop is already unwinding
            # the worker. Forward cancellation at most once and join it.
            worker = asyncio.create_task(execute())
            owner.task = worker
            try:
                await asyncio.shield(worker)
            except asyncio.CancelledError:
                owner.stop()
                await worker
                raise
            finally:
                owner.task = None

        self.running.add(owner)
        supervisor = self.group.create_task(supervise())
        supervisor.add_done_callback(lambda _: self.running.discard(owner))

    def reconcile(self, subscriptions: Iterable[Subscription[M]]) -> None:
        desired = index_sources(subscriptions)
        for key, owner in tuple(self.sources.items()):
            if key not in desired or desired[key].revision != owner.revision:
                self.sources.pop(key).stop()
        for key, source in desired.items():
            if key not in self.sources:
                self._subscribe(source)

    def _subscribe(self, source: Subscription[M]) -> None:
        owner = self.sources[source.path, source.key] = _Owner(source.revision)

        async def send(value: M) -> None:
            if not owner.active:
                raise asyncio.CancelledError
            receipt = asyncio.get_running_loop().create_future()
            self.put(Delivery(value, owner, receipt))
            await receipt

        self._launch(owner, lambda: run_source(source, send, owner.begin_close))

    def schedule(self, command: Command[M]) -> None:
        command.visit(self._submit)

    def _submit(self, path: tuple[str, ...], key: str | None, start: Callable[[], Awaitable[M]] | None) -> None:
        if start is None and key is None:
            # A subtree can contain both named and anonymous pending deliveries.
            for address in tuple(self.jobs):
                if address[0][: len(path)] == path:
                    self.jobs.pop(address).stop()
            return
        owner = _Owner()
        address: _Address = (path, key if key is not None else owner)
        previous = self.jobs.pop(address, None)
        if previous is not None:
            previous.stop()
        if start is None:
            return
        self.jobs[address] = owner

        async def run() -> None:
            try:
                value = await start()
            except BaseException:
                if self.jobs.get(address) is owner:
                    self.jobs.pop(address)
                raise
            if owner.active:
                self.put(Delivery(value, owner, job_key=address))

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
        for owner in set(self.jobs.values()) | set(self.sources.values()) | self.running:
            owner.stop()
        self.jobs.clear()
        self.sources.clear()
