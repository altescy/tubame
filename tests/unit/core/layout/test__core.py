from tubame.core import Alignment


def test_alignment_offsets() -> None:
    assert {a.offset(5, 3) for a in Alignment} == {(x, y) for x in (0, 2, 5) for y in (0, 1, 3)}
    assert Alignment.bottom_trailing.offset(3, 4) == (3, 4)
