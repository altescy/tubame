from tubame import Alert, Dialog, Key, KeyCode, Text
from tubame._events import Emit


def test_safe_default_and_dismissal() -> None:
    view = Alert("ask", "Remove?", title="Confirm", on_confirm=True, on_cancel=False)
    assert view.resolve(None) == ("ask", "cancel")
    assert view.dispatch(("ask", "confirm"), Key(KeyCode.ESCAPE))[1] == Emit(False)
    assert view.dispatch(("ask", "confirm"), "\r")[1] == Emit(True)
    empty = Dialog("info", Text("Tip"), title="Help", on_dismiss=None)
    assert empty.dispatch(None, "\x1b")[1] == Emit(None)
