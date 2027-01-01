import pytest

from tubame.core.layout import Alignment, Child, Layers, Proposal, Size, Tracks


def test_grid_breakpoint_and_remainders() -> None:
    tracks = Tracks(columns=None, min_width=4, gap=1, alignment=Alignment.top_leading)
    children = (Child(lambda _: Size(1, 1)),) * 3
    assert tracks(Proposal(8), children).size == Size(8, 5)
    plan = tracks(Proposal(10), children)
    assert plan.size == Size(10, 3)
    assert [s.proposal.width for s in plan.slots] == [5, 4, 5]
    assert plan.slots[1].x == 6
    assert tracks(Proposal(), ()).size == Size(0, 0)
    with pytest.raises(ValueError):
        Tracks(columns=0, min_width=1, gap=0, alignment=Alignment.center)


def test_layer_measurement() -> None:
    children = (Child(lambda _: Size(3, 3)), Child(lambda p: Size(min(6, p.width or 6), 1)))
    assert Layers(alignment=Alignment.center)(Proposal(), children).size == Size(6, 3)
    plan = Layers(alignment=Alignment.center, base_only=True)(Proposal(), children)
    assert plan.size == Size(3, 3)
    assert plan.slots[1].proposal == Proposal(3, 3) and plan.layered


def test_natural_tracks_include_all_cells_and_limit_the_column_count() -> None:
    def cell(width: int) -> Child:
        return Child(lambda p: Size(width if p.width is None else min(width, p.width), 1))

    cells = (cell(0), cell(1), cell(7))
    for columns, minimum, expected in ((None, 3, 25), (5, 3, 25), (2, 3, 16), (1, 9, 9)):
        tracks = Tracks(columns=columns, min_width=minimum, gap=2, alignment=Alignment.top_leading)
        assert tracks(Proposal(), cells).size.width == expected
