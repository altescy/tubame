"""Compose a child's identity and message mapping across public descriptions."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Never, overload

from ._command import Command, cancel_scope
from ._subscription import Subscription
from ._view import View


@dataclass(frozen=True, slots=True)
class Scope[Local, Parent]:
    """One nonempty child name and a pure conversion to parent messages.

    Apply the same scope to views, commands and subscriptions. Each call
    prefixes one path segment and maps future messages without starting work.
    A retained subscription keeps its original lift until its revision changes.
    """

    name: str
    lift: Callable[[Local], Parent]

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("empty child scope")

    @overload
    def __call__(self, child: View[Local]) -> View[Parent]: ...
    @overload
    def __call__(self, child: Command[Local]) -> Command[Parent]: ...
    @overload
    def __call__(self, child: Subscription[Local]) -> Subscription[Parent]: ...

    def __call__(
        self, child: View[Local] | Command[Local] | Subscription[Local]
    ) -> View[Parent] | Command[Parent] | Subscription[Parent]:
        """Preserve the description kind, including for nested scopes."""
        return child.scope(self.name).map(self.lift)

    def subscriptions(self, sources: Iterable[Subscription[Local]]) -> tuple[Subscription[Parent], ...]:
        """Capture the child's desired sources once, in declaration order."""
        return tuple(self(source) for source in sources)

    def cancel_jobs(self) -> Command[Never]:
        """Cancel finite jobs in this subtree. Omit its sources separately."""
        return cancel_scope(self.name)
