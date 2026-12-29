from pathlib import Path

from examples.pulse.monitor import (
    Action,
    Counters,
    Failure,
    Sample,
    application,
    linux_counters,
    read_sample,
    subscriptions,
)
from tubame import Done, Inline, Size


def test_linux_accounting(tmp_path: Path) -> None:
    (tmp_path / "stat").write_text("cpu  10 2 3 50 5 1 1 1 4 2\n")
    (tmp_path / "meminfo").write_text("MemTotal: 100 kB\nMemFree: 10 kB\nMemAvailable: 30 kB\n")
    assert linux_counters(tmp_path) == Counters(18, 73, 10240, 102400)


def test_host_sample(tmp_path: Path) -> None:
    sample = read_sample(tmp_path)
    assert 0 <= sample.counters.busy <= sample.counters.total
    assert 0 <= sample.counters.free <= sample.counters.ram
    assert 0 <= sample.available <= sample.capacity


def test_monitor_controls() -> None:
    app = application(Path("."))
    state = app.start()
    for msg in (
        Sample(Counters(1, 5, 1, 10), 1, 2, "12:00"),
        Failure("offline"),
        Sample(Counters(3, 10, 2, 10), 1, 2, "12:01"),
    ):
        step = app.send(state, msg)
        assert not isinstance(step, Done)
        state = step[0]
    assert state.model.cpu == 0.4 and not state.model.error
    assert "40.0%" in "".join(state.lines(Size(60, 15)))
    paused = app.send(state, Action.PAUSE)
    assert not isinstance(paused, Done)
    assert not subscriptions(paused[0].model)
    assert app.key(state, "q") == Done(state.model)


def test_inline_layout_follows_sampling() -> None:
    app = application(Path("/long/path/to/the/monitored/filesystem"))
    for columns in (24, 32, 46, 80):
        state = app.start()
        mode = Inline(keep=False)
        size = state.size(mode, columns, 24)
        assert size.height == 6
        for msg in (
            Failure("unavailable"),
            Sample(Counters(1, 5, 1, 10), 512 * 1024**3, 1024**4, "12:00:00"),
            Action.PAUSE,
            Action.SPEED,
            Action.PAUSE,
            Sample(Counters(3, 10, 2, 10), 1, 2, "12:00:01"),
        ):
            step = app.send(state, msg)
            assert not isinstance(step, Done)
            state = step[0]
            size = state.size(mode, columns, 24)
            assert size.height == (12 if state.model.latest else 6)
            lines = state.lines(size)
            assert lines[-1].rstrip().endswith("quit")
            if state.model.latest:
                assert any("Disk free" in line for line in lines)
                assert any("12:00:" in line for line in lines)
                assert any("╰" in line and "╯" in line for line in lines)
