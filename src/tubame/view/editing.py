"""Pure, controlled text editing shared by single-line and multiline views."""

from collections.abc import Callable

from .._events import Emit
from .._render import geometry as geo
from ..events import Input, KeyCode, Mouse
from ..style import Span
from .controls import single_line
from .core import View, segment
from .routing import Context, Control, Reply, Routes


def _vertical(value: str, i: int, delta: int) -> int:
    """Keep the code-point column, clamped to the adjacent logical line."""
    start = value.rfind("\n", 0, i) + 1
    column = i - start
    if delta < 0:
        if start == 0:
            return i
        previous = value.rfind("\n", 0, start - 1) + 1
        return min(previous + column, start - 1)
    end = value.find("\n", i)
    if end < 0:
        return i
    following = value.find("\n", end + 1)
    return min(end + 1 + column, len(value) if following < 0 else following)


def EditableText[M](
    id: str, value: str, *, on_change: Callable[[str], M], label: str = "", multiline: bool = False
) -> View[M]:
    """Editable text with an application-owned value and a session-owned caret."""
    single_line(label)
    single_line(value.replace("\n", "") if multiline else value)
    path = (segment(id),)

    def index(cursor: int | None) -> int:
        return len(value) if cursor is None else min(len(value), cursor)

    def project(ctx: Context) -> geo.Tree:
        target = (*ctx.prefix, id)
        active = ctx.focus == target
        i = index(ctx.cursor if active else None)
        text = ("> " if active else "  ") + f"{label}{value[:i]}_{value[i:]}"
        node = geo.Text((Span(text),), target=target, caret=2 + len(label) + i if active else None)
        return geo.Tree(node, () if active else None)

    def handle(event: Input, cursor: int | None) -> Reply[M] | None:
        if isinstance(event, Mouse) or not event.plain:
            return None
        key = event.value
        i = index(cursor)
        match key:
            case KeyCode.LEFT:
                return Reply(cursor=max(i - 1, 0))
            case KeyCode.RIGHT:
                return Reply(cursor=min(i + 1, len(value)))
            case KeyCode.UP | KeyCode.DOWN if multiline:
                return Reply(cursor=_vertical(value, i, -1 if key == KeyCode.UP else 1))
            case KeyCode.HOME:
                return Reply(cursor=value.rfind("\n", 0, i) + 1)
            case KeyCode.END:
                end = value.find("\n", i)
                return Reply(cursor=end if end >= 0 else len(value))
            case KeyCode.BACKSPACE:
                if not i:
                    return Reply(cursor=i)
                return Reply(Emit(on_change(value[: i - 1] + value[i:])), i - 1)
            case KeyCode.DELETE:
                if i == len(value):
                    return Reply(cursor=i)
                return Reply(Emit(on_change(value[:i] + value[i + 1 :])), i)
            case KeyCode.ENTER if multiline:
                insert = "\n"
            case str() if key.isprintable():
                insert = key
            case _:
                return None
        return Reply(Emit(on_change(value[:i] + insert + value[i:])), i + 1)

    return View(Routes((Control(path, handle),)), project)


def TextField[M](id: str, value: str, *, on_change: Callable[[str], M], label: str = "") -> View[M]:
    """Edit a single-line string. Enter is available for a submit binding."""
    return EditableText(id, value, on_change=on_change, label=label)
