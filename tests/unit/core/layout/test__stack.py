import pytest

from tubame.core.layout import Child, Proposal, Size, Stack


def test_remeasure_after_width_allocation() -> None:
    def measure(p: Proposal) -> Size:
        w = 4 if p.width is None else p.width
        return Size(w, (4 + w - 1) // w)

    plan = Stack("x", gap=1)(Proposal(5), (Child(measure),) * 2)
    assert plan.size == Size(5, 2)
    assert plan.slots[1].x == 3
    assert plan.slots[0].proposal.width == 2


def test_weighted_and_shrinking_slots() -> None:
    def slots(width: int, children: tuple[Child, ...]) -> list[int]:
        return [s.x for s in Stack("x")(Proposal(width), children).slots]

    empty = Child(lambda _: Size(0, 0), 1)
    double = Child(empty.measure, 2)
    assert slots(8, (empty, double, empty)) == [0, 2, 6]
    short = Child(lambda _: Size(1, 1))
    long = Child(lambda p: Size(10 if p.width is None else p.width, 1))
    assert slots(6, (long, short, long)) == [0, 3, 4]
    assert Stack("y")(Proposal(0, 0), ()).size == Size(0, 0)
    with pytest.raises(ValueError):
        Stack("x", gap=-1)
    with pytest.raises(ValueError):
        Proposal(-1)
    with pytest.raises(ValueError):
        Size(2, -1)


def test_single_growing_child_only_skips_an_irrelevant_ideal() -> None:
    offers: list[int | None] = []

    def measure(p: Proposal) -> Size:
        offers.append(p.width)
        return Size(100 if p.width is None else p.width, 1)

    short = Child(lambda p: Size(2 if p.width is None else min(2, p.width), 1))
    growing = Child(measure, grow_x=2)
    stack = Stack("x", gap=1)
    plan = stack(Proposal(10), (short, growing, short))
    assert offers == [4]
    assert [slot.x for slot in plan.slots] == [0, 3, 8]
    for width in (None, 6, 4, 0):
        offers.clear()
        stack(Proposal(width), (short, growing, short))
        assert offers[0] is None
    offers.clear()
    stack(Proposal(10), (growing, growing))
    assert offers.count(None) == 2


def test_invalid_axis_is_rejected() -> None:
    with pytest.raises(ValueError, match="axis"):
        Stack("z")  # pyright: ignore[reportArgumentType] -- untyped caller
