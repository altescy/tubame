"""Pure, controlled text editing shared by single-line and multiline views."""

from bisect import bisect_left, bisect_right
from collections.abc import Callable

from .._events import Emit
from .._input import Input, Key, KeyCode, Mouse, Paste
from .._render import geometry as geo
from .._render.caret import Editor
from .._render.cells import cluster_glyph
from .._render.grapheme import boundaries
from ..style import Palette, RichText, Span, Style
from .controls import ControlState
from .core import View, segment
from .routing import Context, Control, Reply, Routes


def _paste(text: str, multiline: bool) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    return "".join(
        ("\n" if multiline else " ") if ch in "\n\u2028\u2029" else ch
        for ch in normalized
        if ch in "\n\u2028\u2029\u200c\u200d" or ch.isprintable()
    )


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
    id: str,
    value: str,
    *,
    on_change: Callable[[str], M],
    label: str | Callable[[ControlState], str] = "",
    multiline: bool = False,
) -> View[M]:
    """Editable text with an application-owned value and a session-owned caret."""
    if isinstance(label, str):
        single_line(label)
    single_line(value.replace("\n", "") if multiline else value)
    path = (segment(id),)

    stops = range(len(value) + 1) if value.isascii() else tuple(boundaries(value))

    def index(cursor: int | None) -> int:
        return len(value) if cursor is None else stops[bisect_right(stops, cursor) - 1]

    def project(ctx: Context) -> geo.Tree:
        target = (*ctx.prefix, id)
        active = ctx.focus == target
        reveal = ctx.reveal == target
        i = index(ctx.cursor if reveal else None)
        a = index(ctx.selection) if active and ctx.selection is not None else i
        newline = "\n" in value[min(a, i) : max(a, i)]
        if isinstance(label, str):
            prefix = label
        else:
            prefix = label(ControlState(active, ctx.disabled, ctx.monochrome, ctx.theme))
            single_line(prefix)
        # Highlight the next complete grapheme without shifting the rest of the line.
        covered = 0
        if not ctx.monochrome and i < len(value) and value[i] != "\n":
            end = stops[bisect_right(stops, i)]
            if value[i].isascii() or cluster_glyph(value[i:end])[1]:
                covered = end - i
        marker = value[i : i + covered] if covered else "=" if newline else "_"
        text = prefix + value if covered else f"{prefix}{value[:i]}{marker}{value[i:]}"
        editor = Editor(text, len(prefix), len(prefix) + i, covered, monochrome=ctx.monochrome)
        spans = editor.parts()
        if active:
            caret_style = Style(foreground=Palette.primary, bold=True, reverse=bool(covered))
            spans = (*spans[:2], Span(marker, caret_style), *spans[3:])
        if a != i:
            lo = editor.start + min(i, a) + int(a > i and not covered)
            hi = lo + abs(i - a)
            ink = Style(foreground=Palette.on_selection, background=Palette.selection, underline=True)
            rich = RichText(*spans).styled(ink, lo, hi)
            if newline:
                rich = rich.styled(ink, editor.marker, editor.marker + max(1, covered))
            spans = rich.spans

        node = geo.Text(
            spans,
            target=target,
            caret=editor.marker if reveal else None,
            editor=editor,
        )
        return geo.Tree(node, () if reveal else None)

    def handle(event: Input, cursor: int | None, anchor: int | None) -> Reply[M] | None:
        if isinstance(event, Mouse):
            return None
        i = index(cursor)
        a = i if anchor is None else index(anchor)
        start, end = min(i, a), max(i, a)
        ordinal = bisect_left(stops, i)
        left = stops[max(0, ordinal - 1)]
        right = stops[min(len(stops) - 1, ordinal + 1)]

        def change(lo: int, hi: int, insert: str) -> Reply[M]:
            updated = value[:lo] + insert + value[hi:]
            return Reply(Emit(on_change(updated)), lo + len(insert))

        if isinstance(event, Paste):
            insert = _paste(event.text, multiline)
            return change(start, end, insert) if insert else Reply(cursor=cursor, anchor=anchor)
        if event == Key("a", ctrl=True):
            return Reply(cursor=len(value), anchor=0)
        if event.ctrl and not event.alt and event.value in (KeyCode.LEFT, KeyCode.RIGHT):
            # Word motion treats each non-whitespace run as a unit.
            if event.value == KeyCode.LEFT:
                while ordinal and value[stops[ordinal - 1]].isspace():
                    ordinal -= 1
                while ordinal and not value[stops[ordinal - 1]].isspace():
                    ordinal -= 1
            else:
                while ordinal < len(stops) - 1 and not value[stops[ordinal]].isspace():
                    ordinal += 1
                while ordinal < len(stops) - 1 and value[stops[ordinal]].isspace():
                    ordinal += 1
            return Reply(cursor=stops[ordinal], anchor=a if event.shift else None)
        if event.alt or event.ctrl:
            return None
        key = event.value

        def move(to: int) -> Reply[M]:
            return Reply(cursor=index(to), anchor=a if event.shift else None)

        match key:
            case KeyCode.LEFT:
                return move(start if start != end and not event.shift else left)
            case KeyCode.RIGHT:
                return move(end if start != end and not event.shift else right)
            case KeyCode.UP | KeyCode.DOWN if multiline:
                return move(_vertical(value, i, -1 if key == KeyCode.UP else 1))
            case KeyCode.HOME:
                return move(value.rfind("\n", 0, i) + 1)
            case KeyCode.END:
                stop = value.find("\n", i)
                return move(len(value) if stop < 0 else stop)
            case KeyCode.BACKSPACE | KeyCode.DELETE if event.plain:
                if start == end:
                    if key == KeyCode.BACKSPACE:
                        start = left
                    else:
                        end = right
                return change(start, end, "") if start != end else Reply(cursor=i)
            case KeyCode.ENTER if multiline and event.plain:
                return change(start, end, "\n")
            case str() if key.isprintable() or key in ("\u200d", "\u200c"):
                return change(start, end, key)
            case _:
                return None

    return View(Routes((Control(path, handle, multiline=multiline, stops=stops, value=value),)), project)


def single_line(text: str) -> None:
    if text and text.splitlines() != [text]:
        raise ValueError("controls require single-line text")
