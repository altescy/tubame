from tests.support.views import message, snapshot
from tubame.builtin.widgets import Alert, Dialog
from tubame.core import Key, KeyCode, Text


def test_safe_default_and_dismissal() -> None:
    view = Alert("ask", "Remove?", title="Confirm", on_confirm=True, on_cancel=False)
    assert snapshot(view).focus == ("ask", "cancel")
    assert message(view, ("ask", "confirm"), Key(KeyCode.ESCAPE)) is False
    assert message(view, ("ask", "confirm"), "\r") is True
    empty = Dialog("info", Text("Tip"), title="Help", on_dismiss=None)
    assert message(empty, None, "\x1b") is None
