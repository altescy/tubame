from tubame import Alert, Dialog, Key, KeyCode, Text
from tubame._events import Emit
from tubame._view.core import routes_of, view_key


def test_safe_default_and_dismissal() -> None:
    view = Alert("ask", "Remove?", title="Confirm", on_confirm=True, on_cancel=False)
    assert routes_of(view).resolve(None) == ("ask", "cancel")
    assert view_key(view, ("ask", "confirm"), Key(KeyCode.ESCAPE))[1] == Emit(False)
    assert view_key(view, ("ask", "confirm"), "\r")[1] == Emit(True)
    empty = Dialog("info", Text("Tip"), title="Help", on_dismiss=None)
    assert view_key(empty, None, "\x1b")[1] == Emit(None)
