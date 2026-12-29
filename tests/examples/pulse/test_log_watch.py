from pathlib import Path

from examples.pulse.log_watch import WINDOW, Action, application, read_batch, severity
from tubame import Done, Size


def test_partial_utf8_truncation_and_rotation(tmp_path: Path) -> None:
    path = tmp_path / "app.log"
    path.write_bytes(b"start\r\n" + "日".encode()[:1])
    first = read_batch(path, None)
    assert first.entries == ("start",)
    with path.open("ab") as writer:
        writer.write("日".encode()[1:] + b"\n")
    second = read_batch(path, first.cursor)
    assert second.entries == ("日",) and not second.reset
    path.write_text("new\n")
    shorter = read_batch(path, second.cursor)
    assert shorter.reset and shorter.entries == ("new",)
    path.rename(tmp_path / "old")
    path.write_bytes(b"x" * (WINDOW + 5) + b"\nlast\n")
    rotated = read_batch(path, shorter.cursor)
    assert rotated.reset and rotated.entries == ("last",)
    assert not read_batch(path, rotated.cursor).entries


def test_bounded_history_and_filter(tmp_path: Path) -> None:
    path = tmp_path / "app.log"
    path.write_text("before\n" + "DEBUG normal\n" * 204 + "warning slow\nfatal timeout\n")
    app = application(path)
    result = app.send(app.start(), read_batch(path, None))
    assert not isinstance(result, Done)
    state = result[0]
    assert len(state.model.entries) == 200
    assert severity("noerror") == "Other"
    step = app.send(state, Action.FILTER)
    assert not isinstance(step, Done)
    screen = "".join(step[0].lines(Size(60, 17)))
    assert "normal" not in screen and "slow" in screen and "timeout" in screen
