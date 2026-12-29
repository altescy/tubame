from pathlib import Path

from examples.pulse import log_watch, main, monitor
from tubame import Done
from tubame.testing import Pilot


def test_paused_owners_are_independent(tmp_path: Path) -> None:
    app = main.application(tmp_path, tmp_path / "events.log")
    state = app.start()
    for key, owners in (
        ("3", {"host", "logs"}),
        (" ", {"host"}),
        ("1", {"host"}),
        (" ", set[str]()),
        ("3", set[str]()),
        (" ", {"logs"}),
    ):
        step = app.key(state, key)
        assert not isinstance(step, Done)
        state = step[0]
        assert {s.path[0] for s in main.subscriptions(state.model)} == owners
    for msg in (main.Host(monitor.Failure("offline")), main.Log(log_watch.Failure("missing"))):
        change = app.send(state, msg)
        assert not isinstance(change, Done)
        state = change[0]
    assert state.model.host.error == "offline" and state.model.logs.error == "missing"


def test_page_actions_from_tab_focus(tmp_path: Path) -> None:
    pilot = Pilot(main.application(tmp_path, tmp_path / "events.log"), columns=40)
    pilot.expect_text("q quit")
    pilot.press("s")
    pilot.expect_text("Every 2s")
    for i in range(40):
        pilot.send(main.Host(monitor.Sample(monitor.Counters(i, i * 2, 10, 20), 10, 20, "12:00")))
    assert pilot.state.model.host.history == (0.5,) * 36
    pilot.expect_text("50.0%")
    pilot.press("2", "r")
    pilot.expect_focus("pages", "1")
    assert pilot.state.model.disk.busy
    pilot.press("3", "f")
    pilot.expect_focus("pages", "2")
    pilot.expect_text("No warnings")
    pilot.press("?")
    pilot.expect_text("toggles this page")
    pilot.press("?", "1")
    pilot.expect_focus("pages", "0")
    pilot.expect_text("q quit")


def test_pointer_then_keyboard(tmp_path: Path) -> None:
    pilot = Pilot(main.application(tmp_path, tmp_path / "events.log"), columns=80)
    for label in ("Pause", "3 Logs", "Issues only"):
        y, row = next((i, line) for i, line in enumerate(pilot.lines) if label in line)
        pilot.click(row.index(label), y)
    assert pilot.state.model.host.paused and pilot.state.model.logs.problems
    pilot.press("f", "1")
    assert not pilot.state.model.logs.problems
    pilot.expect_text("Resume")
