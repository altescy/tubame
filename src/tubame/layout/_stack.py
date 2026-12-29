"""Weighted main-axis allocation and cross-axis alignment."""

from dataclasses import KW_ONLY, dataclass
from typing import Literal

from ._core import Alignment, Child, Plan, Proposal, Size, Slot


def share(ideal: list[int], weights: list[int], budget: int) -> list[int]:
    """Water-fill when shrinking; otherwise give flexible children leftover cells."""
    extra = budget - sum(ideal)
    if extra < 0:
        sizes = [0] * len(ideal)
        order = sorted(range(len(ideal)), key=ideal.__getitem__)
        for index, i in enumerate(order):
            count = len(order) - index
            if ideal[i] > budget // count:
                q, r = divmod(budget, count)
                for j, child in enumerate(sorted(order[index:])):
                    sizes[child] = q + int(j < r)
                break
            sizes[i] = ideal[i]
            budget -= ideal[i]
        return sizes
    total = sum(weights)
    if not total:
        return ideal
    sizes = [n + extra * w // total for n, w in zip(ideal, weights, strict=True)]
    order = sorted(range(len(weights)), key=lambda i: -(extra * weights[i] % total))
    for i in order[: budget - sum(sizes)]:
        sizes[i] += 1
    return sizes


@dataclass(frozen=True, slots=True)
class Stack:
    """Lay out children along x or y, with a nonnegative gap in cells."""

    axis: Literal["x", "y"]
    _: KW_ONLY
    gap: int = 0
    alignment: Alignment = Alignment.top_leading

    def __post_init__(self) -> None:
        if self.axis not in ("x", "y"):
            raise ValueError("stack axis must be 'x' or 'y'")
        if self.gap < 0:
            raise ValueError("negative gap")

    def __call__(self, p: Proposal, children: tuple[Child, ...]) -> Plan:
        horizontal = self.axis == "x"
        limit = p.width if horizontal else p.height

        def offer(n: int | None) -> Proposal:
            return Proposal(n, p.height) if horizontal else Proposal(p.width, n)

        count = max(0, len(children) - 1)
        weights = [c.weight or (c.grow_x if horizontal else c.grow_y) for c in children]
        # A single flexible pane gets the remainder both when growing and
        # when shrinking, provided no sibling is wider than that remainder.
        # Reserve the full gap only if even all-positive ideals can afford it.
        flexible = None
        if (
            horizontal
            and limit is not None
            and (not self.gap or limit >= count * self.gap + len(children))
            and weights.count(0) == len(children) - 1
        ):
            flexible = next(i for i, weight in enumerate(weights) if weight)

        natural = offer(None)
        ideal: list[int] = []
        for i, child in enumerate(children):
            if i == flexible:
                ideal.append(0)
            else:
                size = child.measure(natural)
                ideal.append(size.width if horizontal else size.height)
        if flexible is not None and limit is not None and limit - count * self.gap - sum(ideal) < max(ideal):
            ideal[flexible] = children[flexible].measure(natural).width
        gap = self.gap if limit is None else min(self.gap, max(0, limit - sum(n > 0 for n in ideal)) // max(count, 1))
        budget = sum(ideal) if limit is None else limit - count * gap
        lengths = share(ideal, weights, budget)
        finals = [c.measure(offer(n)) for c, n in zip(children, lengths, strict=True)]
        cross = max((s.height if horizontal else s.width for s in finals), default=0)
        cursor = 0
        slots: list[Slot] = []
        for i, (final, n) in enumerate(zip(finals, lengths, strict=True)):
            if i:
                cursor += gap
            x, y = (
                self.alignment.offset(0, cross - final.height)
                if horizontal
                else self.alignment.offset(cross - final.width, 0)
            )
            slots.append(Slot(cursor if horizontal else x, y if horizontal else cursor, offer(n)))
            cursor += n
        return Plan(Size(cursor, cross) if horizontal else Size(cross, cursor), tuple(slots))
