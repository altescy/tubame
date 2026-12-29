"""Row-major tracks and aligned layers."""

from dataclasses import dataclass

from ._core import Alignment, Child, Plan, Proposal, Size, Slot
from ._stack import share


@dataclass(frozen=True, slots=True, kw_only=True)
class Tracks:
    """Use equal-width columns with the same defaults as Grid."""

    columns: int | None = None
    min_width: int = 20
    gap: int = 0
    alignment: Alignment = Alignment.top_leading

    def __post_init__(self) -> None:
        if self.columns is not None and self.columns < 1 or self.min_width < 1 or self.gap < 0:
            raise ValueError("invalid grid dimensions")

    def __call__(self, p: Proposal, children: tuple[Child, ...]) -> Plan:
        if not children:
            return Plan(Size(0, 0), ())
        width = p.width
        if width is None:
            count, width = natural_tracks(self, len(children), max(c.measure(Proposal()).width for c in children))
        else:
            count = self.columns or max(1, (width + self.gap) // (self.min_width + self.gap))
            count = min(count, len(children))
        gap = min(self.gap, max(0, width - count) // max(1, count - 1))
        q, r = divmod(width - gap * (count - 1), count)
        widths = [q + int(i < r) for i in range(count)]
        rows = list(range(0, len(children), count))
        heights = [
            max(c.measure(Proposal(widths[j])).height for j, c in enumerate(children[i : i + count])) for i in rows
        ]
        gap_y = self.gap
        if p.height is not None:
            gap_y = min(gap_y, max(0, p.height - sum(h > 0 for h in heights)) // max(1, len(rows) - 1))
            heights = share(heights, [0] * len(rows), p.height - gap_y * (len(rows) - 1))
        slots: list[Slot] = []
        y = 0
        for i, h in zip(rows, heights, strict=True):
            x = 0
            for j, c in enumerate(children[i : i + count]):
                w = widths[j]
                offer = Proposal(w, h)
                s = c.measure(offer)
                dx, dy = self.alignment.offset(w - s.width, h - s.height)
                slots.append(Slot(x + dx, y + dy, offer))
                x += w + gap
            y += h + gap_y
        return Plan(Size(width, y - gap_y), tuple(slots))


def natural_tracks(layout: Tracks, items: int, widest: int) -> tuple[int, int]:
    """Column count and total width under an unbounded width proposal."""
    count = min(layout.columns or items, items)
    return count, max(layout.min_width, widest) * count + layout.gap * max(0, count - 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Layers:
    """Align overlapping children, optionally measuring only the base for size."""

    alignment: Alignment = Alignment.center
    base_only: bool = False

    def __call__(self, p: Proposal, children: tuple[Child, ...]) -> Plan:
        measured = [c.measure(p) for c in (children[:1] if self.base_only else children)]
        w = max((s.width for s in measured), default=0)
        h = max((s.height for s in measured), default=0)
        slots: list[Slot] = []
        for i, c in enumerate(children):
            offer = Proposal(w, h) if self.base_only and i else p
            s = c.measure(offer)
            x, y = self.alignment.offset(w - s.width, h - s.height)
            slots.append(Slot(x, y, offer))
        return Plan(Size(w, h), tuple(slots), layered=True)
