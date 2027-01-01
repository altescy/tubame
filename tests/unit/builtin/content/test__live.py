import pytest

from tests.support.views import snapshot
from tubame.builtin.content import Spinner
from tubame.core import Palette, Size, Text


def test_spinner_tick() -> None:
    assert snapshot(Spinner(3, frames=("a", "b"))).cells(Size(44, 1)) == snapshot(
        Text("b").foreground(Palette.primary)
    ).cells(Size(44, 1))
    with pytest.raises(ValueError):
        Spinner(0, frames=())
