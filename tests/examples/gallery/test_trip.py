from examples.gallery.trip import Trip, app
from tubame import Key, KeyCode
from tubame.testing import Pilot


def test_invalid_submit_reveals_first_error_and_rechecks_related_fields() -> None:
    screen = Pilot(app, columns=52, rows=12)
    assert "!" not in "".join(screen.lines)
    screen.press(KeyCode.ENTER)
    screen.expect_focus("trip", "origin")
    screen.paste(" Tokyo ")
    screen.press(KeyCode.TAB)
    screen.paste("tokyo")
    screen.press(KeyCode.ENTER)
    screen.expect_focus("trip", "destination")
    screen.expect_text("! Choose a different city.")
    screen.press(Key(KeyCode.TAB, shift=True), Key("a", ctrl=True))
    screen.paste(" Osaka ")
    assert "!" not in "".join(screen.lines)
    screen.press(KeyCode.ENTER)
    assert screen.done and screen.state.model == Trip("Osaka", "tokyo", accepted=True)


def test_click_and_keyboard_share_validation_and_cancel_remains_available() -> None:
    screen = Pilot(app, columns=52, rows=12)
    screen.click(4, 7)
    screen.expect_focus("trip", "origin")
    screen.expect_text("! Enter a departure city.")
    assert screen.state.model.attempted
    before = screen.state.model
    screen.press(Key(KeyCode.TAB, shift=True))
    screen.expect_focus("trip", "cancel")
    screen.press(KeyCode.ENTER)
    assert screen.done and screen.state.model == before
