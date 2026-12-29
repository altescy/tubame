import pytest

from tubame import Palette, Spinner, Text
from tubame._view.core import project


def test_spinner_tick() -> None:
    assert project(Spinner(3, frames=("a", "b")), None) == project(Text("b").foreground(Palette.primary), None)
    with pytest.raises(ValueError):
        Spinner(0, frames=())
