import pytest

from tubame.core import EditableText, Key, KeyCode
from tubame.core._events import Emit
from tubame.core._view.core import routes_of


@pytest.mark.parametrize(
    ("cursor", "key", "expected"),
    [
        (2, KeyCode.DOWN, 5),
        (5, KeyCode.UP, 1),
        (5, KeyCode.DOWN, 7),
        (0, KeyCode.UP, 0),
        (8, KeyCode.DOWN, 8),
        (7, KeyCode.HOME, 6),
        (2, KeyCode.END, 3),
    ],
)
def test_logical_lines(cursor: int, key: KeyCode, expected: int) -> None:
    field = EditableText("n", "abc\nx\nyz", multiline=True, on_change=str)
    reply = routes_of(field).dispatch(("n",), Key(key), cursor)[1]
    assert reply.cursor == expected and reply.message is None


def test_split_and_join() -> None:
    field = EditableText("n", "a\nb", multiline=True, on_change=str)
    assert routes_of(field).dispatch(("n",), Key("\r"), 1)[1].message == Emit("a\n\nb")
    assert routes_of(field).dispatch(("n",), Key(KeyCode.DELETE), 1)[1].message == Emit("ab")
    with pytest.raises(ValueError):
        EditableText("n", "\r\n", multiline=True, on_change=str)
