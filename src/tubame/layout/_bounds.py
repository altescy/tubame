"""Single-child insets, constraints and expansion."""

from dataclasses import dataclass

from ._core import Alignment, Child, Layout, Plan, Proposal, Size, Slot, cap


@dataclass(frozen=True, slots=True)
class Bounds:
    fixed: int | None = None
    minimum: int = 0
    maximum: int | None = None
    grow: int = 0

    def __post_init__(self) -> None:
        if self.minimum < 0 or self.maximum is not None and self.maximum < self.minimum:
            raise ValueError("invalid frame bounds")
        if self.fixed is not None and (self.fixed < self.minimum or self.fixed != cap(self.fixed, self.maximum)):
            raise ValueError("fixed extent outside frame bounds")

    def offer(self, limit: int | None) -> int | None:
        maximum = self.fixed if self.fixed is not None else self.maximum
        return limit if maximum is None else cap(maximum, limit)

    def resolve(self, natural: int, offer: int | None) -> int:
        if offer is not None and (self.fixed is not None or self.grow):
            return offer
        return cap(max(self.minimum, natural), offer)


@dataclass(frozen=True, slots=True)
class FrameLayout:
    x: Bounds
    y: Bounds
    alignment: Alignment

    def __call__(self, p: Proposal, children: tuple[Child, ...]) -> Plan:
        if len(children) != 1:
            raise ValueError("frame and expand require exactly one child")
        inner = Proposal(self.x.offer(p.width), self.y.offer(p.height))
        s = children[0].measure(inner)
        w, h = self.x.resolve(s.width, inner.width), self.y.resolve(s.height, inner.height)
        x, y = self.alignment.offset(w - s.width, h - s.height)
        return Plan(Size(w, h), (Slot(x, y, inner),))


def frame(
    *,
    width: int | None = None,
    height: int | None = None,
    min_width: int = 0,
    max_width: int | None = None,
    min_height: int = 0,
    max_height: int | None = None,
    alignment: Alignment = Alignment.top_leading,
) -> Layout:
    """Constrain one child in terminal cells and align it inside the frame."""
    return FrameLayout(Bounds(width, min_width, max_width), Bounds(height, min_height, max_height), alignment)


def expand(
    *, horizontal: bool = True, vertical: bool = False, weight: int = 1, alignment: Alignment = Alignment.top_leading
) -> Layout:
    """Grow one child along the chosen axes with a positive allocation weight."""
    if weight <= 0 or not (horizontal or vertical):
        raise ValueError("expansion requires a positive weight and at least one axis")
    return FrameLayout(Bounds(grow=weight if horizontal else 0), Bounds(grow=weight if vertical else 0), alignment)


def padding(n: int = 1) -> Layout:
    """Inset one child by a nonnegative number of cells on every side."""
    if n < 0:
        raise ValueError("negative padding")

    def layout(p: Proposal, children: tuple[Child, ...]) -> Plan:
        if len(children) != 1:
            raise ValueError("padding requires exactly one child")

        def inset(k: int | None) -> int | None:
            return None if k is None else max(0, k - 2 * n)

        inner = Proposal(inset(p.width), inset(p.height))
        s = children[0].measure(inner)
        return Plan(Size(cap(s.width + 2 * n, p.width), cap(s.height + 2 * n, p.height)), (Slot(n, n, inner),))

    return layout
