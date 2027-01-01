"""Two-pane sizing using only the public Layout protocol."""

from dataclasses import dataclass
from typing import Literal

from tubame.core import Child, Plan, Proposal, Size, Slot


@dataclass(frozen=True, slots=True)
class FitRow:
    """Place whole children on one row in order, skipping those too wide.

    The optional last child reservation is in addition to the gap, in
    terminal cells. Use passive children: zero-size slots do not disable input.
    """

    gap: int = 0
    keep_last: bool = False

    def __post_init__(self) -> None:
        if self.gap < 0:
            raise ValueError("negative gap")

    def __call__(self, p: Proposal, children: tuple[Child, ...]) -> Plan:
        """Measure each item's natural width once per layout call."""
        widths = tuple(child.measure(Proposal()).width for child in children)
        natural = sum(widths) + self.gap * max(0, len(widths) - 1)
        width = natural if p.width is None else min(natural, p.width)
        height = 0 if p.height == 0 else 1
        reserve = widths[-1] + self.gap if self.keep_last and widths and widths[-1] <= width else 0
        slots: list[Slot] = []
        x = 0
        for i, cells in enumerate(widths):
            left = x + self.gap if x else 0
            limit = width if i == len(widths) - 1 else width - reserve
            if left + cells > limit:
                slots.append(Slot(x, 0, Proposal(0, 0)))
                continue
            slots.append(Slot(left, 0, Proposal(cells, height)))
            x = left + cells
        return Plan(Size(width, height), tuple(slots))


@dataclass(frozen=True, slots=True)
class Split:
    """Divide a Group's two children along x or y, keeping their declaration order.

    Positive weights share the available cells (round down the first).
    Bounds constrain the first pane; equal bounds fix its size. Below
    collapse_below the chosen pane takes the entire axis. A zero slot clips
    painting, not key bindings: the application still owns input policy.
    """

    axis: Literal["x", "y"]
    weights: tuple[int, int] = (1, 1)
    minimum: int = 0
    maximum: int | None = None
    collapse_below: int = 0
    keep: Literal[0, 1] = 0

    def __post_init__(self) -> None:
        if self.axis not in ("x", "y") or self.keep not in (0, 1):
            raise ValueError("invalid split axis or pane")
        if len(self.weights) != 2 or min(self.weights) <= 0 or min(self.minimum, self.collapse_below) < 0:
            raise ValueError("invalid split dimensions")
        if self.maximum is not None and self.maximum < self.minimum:
            raise ValueError("maximum below minimum")

    def sizes(self, cells: int) -> tuple[int, int]:
        """Return both extents in cells. Negative space raises ValueError."""
        if cells < 0:
            raise ValueError("negative split extent")
        if cells < self.collapse_below:
            return (cells, 0) if self.keep == 0 else (0, cells)
        first = max(self.minimum, cells * self.weights[0] // sum(self.weights))
        first = min(cells, first if self.maximum is None else min(first, self.maximum))
        return first, cells - first

    def __call__(self, p: Proposal, children: tuple[Child, ...]) -> Plan:
        """Fill bounded axes; use the children's natural extents on unbounded axes."""
        if len(children) != 2:
            raise ValueError("Split needs two children")
        horizontal = self.axis == "x"
        extent, cross = (p.width, p.height) if horizontal else (p.height, p.width)
        if extent is None:
            natural = tuple(child.measure(p) for child in children)
            first, second = (s.width if horizontal else s.height for s in natural)
            first = max(self.minimum, first)
            if self.maximum is not None:
                first = min(first, self.maximum)
            extent = first + second
        else:
            first, second = self.sizes(extent)
        if cross is None:
            measured = (
                child.measure(Proposal(n, None) if horizontal else Proposal(None, n))
                for child, n in zip(children, (first, second), strict=True)
                if n
            )
            cross = max((s.height if horizontal else s.width for s in measured), default=0)
        if horizontal:
            return Plan(
                Size(extent, cross), (Slot(0, 0, Proposal(first, cross)), Slot(first, 0, Proposal(second, cross)))
            )
        return Plan(Size(cross, extent), (Slot(0, 0, Proposal(cross, first)), Slot(0, first, Proposal(cross, second))))
