import pytest

from tubame.builtin.layout import FitRow, Split
from tubame.core import Child, Proposal, Size, Slot


def test_split_constraints_and_collapse() -> None:
    layout = Split("x", (1, 2), minimum=10, maximum=32, collapse_below=24, keep=1)
    assert layout.sizes(0) == (0, 0)
    assert layout.sizes(23) == (0, 23)
    assert layout.sizes(24) == (10, 14)
    assert layout.sizes(61) == (20, 41)
    assert layout.sizes(101) == (32, 69)
    with pytest.raises(ValueError):
        Split("x", minimum=5, maximum=4)
    with pytest.raises(ValueError):
        Split("y", (1, 0))
    with pytest.raises(ValueError):
        layout(Proposal(), ())


def test_split_fits_axes_and_respects_natural_extent() -> None:
    children = (Child(lambda _: Size(4, 1)), Child(lambda _: Size(6, 2)))
    assert Split("x")(Proposal(), children).size == Size(10, 2)
    assert Split("y")(Proposal(), children).size == Size(6, 3)
    assert Split("y")(Proposal(7, 5), children).slots == (Slot(0, 0, Proposal(7, 2)), Slot(0, 2, Proposal(7, 3)))
    assert Split("x")(Proposal(0, 0), children).size == Size(0, 0)


def test_fit_row_accepts_arbitrary_children_and_measures_once() -> None:
    calls: list[Proposal] = []

    def measure(p: Proposal) -> Size:
        calls.append(p)
        return Size(4, 1)

    children = (Child(measure), Child(lambda _: Size(10, 1)), Child(measure))
    plan = FitRow(gap=1)(Proposal(9, 1), children)
    assert plan.slots == (Slot(0, 0, Proposal(4, 1)), Slot(4, 0, Proposal(0, 0)), Slot(5, 0, Proposal(4, 1)))
    assert calls == [Proposal(), Proposal()]
    with pytest.raises(ValueError):
        FitRow(gap=-1)
