"""Cell geometry and pure layout policies, independent of messages and I/O."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class Alignment(Enum):
    """Position within surplus space; odd center remainders go right or down."""

    top_leading = (0, 0)
    top = (1, 0)
    top_trailing = (2, 0)
    leading = (0, 1)
    center = (1, 1)
    trailing = (2, 1)
    bottom_leading = (0, 2)
    bottom = (1, 2)
    bottom_trailing = (2, 2)

    def offset(self, dx: int, dy: int) -> tuple[int, int]:
        """Align a child within the unused horizontal and vertical cells."""
        return dx * self.value[0] // 2, dy * self.value[1] // 2


@dataclass(frozen=True, slots=True)
class Proposal:
    """Maximum width and height in cells. None requests the natural length."""

    width: int | None = None
    height: int | None = None

    def __post_init__(self) -> None:
        if any(n is not None and n < 0 for n in (self.width, self.height)):
            raise ValueError("negative proposal")


@dataclass(frozen=True, slots=True)
class Size:
    """A resolved, nonnegative extent in cells."""

    width: int
    height: int

    def __post_init__(self) -> None:
        if min(self.width, self.height) < 0:
            raise ValueError("negative size")


@dataclass(frozen=True, slots=True)
class Slot:
    """Child origin relative to its parent, and final layout constraints."""

    x: int
    y: int
    proposal: Proposal


@dataclass(frozen=True, slots=True)
class Plan:
    """A container size and one slot per child in declaration order."""

    size: Size
    slots: tuple[Slot, ...]
    layered: bool = False


@dataclass(frozen=True, slots=True)
class Child:
    """A read-only measurement function. Positive weights identify spacers."""

    measure: Callable[[Proposal], Size]
    weight: int = 0
    grow_x: int = 0
    grow_y: int = 0


class Layout(Protocol):
    """A pure policy: measure children as needed, then return their final placements."""

    def __call__(self, p: Proposal, children: tuple[Child, ...], /) -> Plan: ...


def cap(n: int, limit: int | None) -> int:
    """Apply an optional upper bound to a cell count."""
    return n if limit is None else min(n, limit)
