import pytest

from tubame.builtin.content import BarChart, Sparkline
from tubame.core import App, Done, Size


def test_scale_and_truncate() -> None:
    app = App[int, int](initial=0, view=lambda _: Sparkline([-1, 0, 1]), update=lambda n, _: Done(n))
    assert app.start().lines(Size(2, 1)) == ("▅█",)
    with pytest.raises(ValueError):
        Sparkline([float("inf")])
    with pytest.raises(ValueError):
        BarChart([("bad", -1)])


def test_bars_share_scale_on_resize() -> None:
    app = App[int, int](initial=0, view=lambda _: BarChart([("long label", 1), ("x", 2)]), update=lambda n, _: Done(n))
    state = app.start()
    for width in range(1, 40):
        one, two = state.lines(Size(width, 8))
        assert one.count("█") == round(two.count("█") / 2)
