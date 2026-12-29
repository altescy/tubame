from pathlib import Path

from examples.pulse.dashboard import DARK, LIGHT, Action, Failed, Model, Reading, amount, measure, update, view
from tubame import App, Done, Size


def test_dashboard_workflow(tmp_path: Path) -> None:
    for n in range(1, 9):
        (tmp_path / f"test-{n}").write_bytes(b"x" * n)
    (tmp_path / "alias").symlink_to(tmp_path / "test-8")
    (tmp_path / "subdir").mkdir()
    reading = measure(tmp_path)
    assert reading.files == 8
    assert [e.size for e in reading.largest] == [8, 7, 6, 5, 4]
    model = Model(tmp_path, reading)
    started = update(model, Action.REFRESH)
    assert not isinstance(started, Done)
    assert started[0].busy
    failed = update(started[0], Failed("read failed"))
    assert not isinstance(failed, Done)
    assert failed[0].reading == reading
    assert not failed[0].busy
    successful = update(failed[0], reading)
    assert not isinstance(successful, Done)
    assert successful[0] == model
    assert update(model, Action.CLOSE) == Done(model)


def test_themes_change_cells_not_layout() -> None:
    reading = Reading(1024, 512, 512, 0, 0, (), "12:34:56")
    model = Model(Path("."), reading)
    dark = App(initial=model, view=view, update=update, theme=DARK).start()
    light = App(initial=model, view=view, update=update, theme=LIGHT).start()
    size = Size(52, 24)
    assert dark.cells(size) != light.cells(size)
    assert dark.lines(size) == light.lines(size)
    assert "50.0%" in "".join(dark.lines(size))
    assert amount(1024) == "1.0 KiB"
    for width in (1, 2, 7, 20):
        assert all(len(row) <= width for row in dark.cells(Size(width, 5)))
