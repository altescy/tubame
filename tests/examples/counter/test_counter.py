from typing import assert_type

from examples.counter.main import Model, Msg
from examples.counter.main import app as counter
from tubame import App, Done, FullScreen, Inline, KeyCode
from tubame.testing import Pilot


def test_readme_counter() -> None:
    assert_type(counter, App[Model, Msg])
    for mode in (Inline(keep=False), FullScreen()):
        state = counter.start()
        size = state.size(mode, 80, 12)
        for key in ("\r", "\t", "\t"):
            step = counter.key(state, key)
            assert not isinstance(step, Done)
            state, _ = step
        assert state.focus == ("ok",)
        lines = state.lines(size)
        assert "Count: 1" in lines[0]
        assert "Add 1" in lines[2] and "Subtract 1" in lines[2] and "› Accept" in lines[2]
        assert "Esc accept" in lines[-1]
        assert counter.key(state, "\r") == Done(Model(1))


def test_adjust_without_moving_focus() -> None:
    pilot = Pilot(counter)
    pilot.press("+", "+", "-")
    pilot.expect_text("Count: 1")
    pilot.expect_focus("inc")
    pilot.press(KeyCode.TAB, KeyCode.ENTER)
    pilot.expect_text("Count: 0")
    pilot.press(KeyCode.ESCAPE)
    assert pilot.done
