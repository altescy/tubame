from io import StringIO

import pytest

from examples.csv_viewer import application
from tubame import Done, Key, KeyCode, Mouse, Size


@pytest.mark.parametrize("source", ["", "City,\n", "City,Code\nTokyo\n"])
def test_invalid_csv(source: str) -> None:
    with pytest.raises(ValueError):
        application(StringIO(source))


def test_filter_and_click() -> None:
    app = application(StringIO('City,Code\n"Tokyo, Japan",TYO\nOsaka,OSA\n'))
    step = app.key(app.start(), "y")
    assert not isinstance(step, Done)
    state = step[0]
    size = Size(50, 16)
    assert "1 of 2" in state.lines(size)[0]
    clicked = app.mouse(state, Mouse(47, 5), size)
    assert not isinstance(clicked, Done)
    dialog = clicked[0]
    assert dialog.model.detail == app.initial.rows[0]
    back = app.key(dialog, Key(KeyCode.ESCAPE))
    assert not isinstance(back, Done)
    assert back[0].focus == ("rows", "1")
