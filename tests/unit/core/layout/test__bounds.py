import pytest

from tubame.core.layout import Alignment, Child, Proposal, Size, expand, frame


def test_bounds_and_parent_priority() -> None:
    child = Child(lambda _: Size(1, 1))
    layout = frame(min_width=6, min_height=3, alignment=Alignment.center)
    plan = layout(Proposal(5), (child,))
    assert plan.size == Size(5, 3)
    assert (plan.slots[0].x, plan.slots[0].y) == (2, 1)
    assert expand()(Proposal(8, 3), (child,)).size == Size(8, 1)
    assert expand()(Proposal(), (child,)).size == Size(1, 1)
    with pytest.raises(ValueError):
        frame(min_width=3, max_width=2)
    with pytest.raises(ValueError):
        frame(width=-1)
    with pytest.raises(ValueError):
        expand(weight=0)
