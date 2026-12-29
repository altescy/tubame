from io import StringIO

import pytest

from examples.workbench.csv_viewer import application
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
    clicked = app.mouse(state, Mouse(47, 5), size=size)
    assert not isinstance(clicked, Done)
    dialog = clicked[0]
    assert dialog.model.detail == app.initial.rows[0]
    back = app.key(dialog, Key(KeyCode.ESCAPE))
    assert not isinstance(back, Done)
    assert back[0].focus == ("rows", "1")


def test_detail_keeps_distant_rows_visible() -> None:
    app = application(["ID,Name,Status", *(f"{i:05},Item {i:05},OK" for i in range(10_000))])
    size = Size(77, 14)
    state = app.start().focused("rows", "128")
    first = state.lines(size)
    ids = [f"{i:05}" for i in range(120, 128)]
    assert [row[2:7] for row in first[5:13]] == ids
    for key in ("\r", Key(KeyCode.DOWN), Key(KeyCode.UP)):
        step = app.key(state, key)
        assert not isinstance(step, Done)
        state = step[0]
        assert state.focus == ("detail", "close")
        lines = state.lines(size)
        assert [row[2:7] for row in lines[5:13]] == ids
        assert not lines[12].startswith("›")
        assert state.hit_test(size, 3, 12) is None
    closed = app.key(state, "\x1b")
    assert not isinstance(closed, Done)
    assert closed[0].lines(size) == first


@pytest.mark.parametrize("blurred", [True, False])
def test_click_opens_record_without_moving_background(blurred: bool) -> None:
    app = application(["ID,Name", *(f"{i:04},Entry {i}" for i in range(180))])
    state = app.start().focused("rows", "128")
    if blurred:
        state = state.focused("filter")
    size = Size(77, 14)
    before = [r[2:6] for r in state.lines(size)[5:13]]
    assert before[0] == "0120"
    step = app.mouse(state, Mouse(3, 6), size=size)
    assert not isinstance(step, Done)
    modal = step[0]
    assert modal.model.detail == app.initial.rows[121]
    assert [r[2:6] for r in modal.lines(size)[5:13]] == before
    step = app.key(modal, "\x1b")
    assert not isinstance(step, Done)
    assert step[0].focus == ("rows", "122")
    assert [r[2:6] for r in step[0].lines(size)[5:13]] == before


def test_close_preserves_clicked_row_and_both_scroll_edges() -> None:
    app = application(["ID,Name,Status", *(f"{i:05},Item {i:05},OK" for i in range(10000))])
    state = app.start().focused("rows", "250")
    size = Size(77, 14)
    for event, selected, top in (
        (Mouse(3, 7), None, 242),
        ("\x1b", 244, 242),
        (Key(KeyCode.UP), 243, 242),
        (Key(KeyCode.UP), 242, 242),
        (Key(KeyCode.UP), 241, 241),
        (Key(KeyCode.DOWN), 242, 241),
        (Mouse(3, 12), None, 241),
        ("\x1b", 248, 241),
        (Key(KeyCode.DOWN), 249, 242),
    ):
        step = app.mouse(state, event, size=size) if isinstance(event, Mouse) else app.key(state, event, size=size)
        assert not isinstance(step, Done)
        state = step[0]
        lines = state.lines(size)
        assert [int(row[2:7]) for row in lines[5:13]] == list(range(top, top + 8))
        if selected is not None:
            assert state.focus == ("rows", str(selected + 1))
            assert lines[5 + selected - top].startswith("›")
            assert state.hit_test(size, 3, 5 + selected - top) == state.focus


def test_empty_filter_preserves_header_and_restores_rows() -> None:
    app = application(["City,Code", "Osaka,OSA"])
    step = app.key(app.start(), "z")
    assert not isinstance(step, Done)
    state = step[0]
    lines = state.lines(Size(50, 12))
    assert "City" in lines[4] and "No matching records" in lines[5]
    assert ("rows", "1") not in state.focus_paths()
    restored = app.key(state, Key(KeyCode.BACKSPACE))
    assert not isinstance(restored, Done)
    assert ("rows", "1") in restored[0].focus_paths()
