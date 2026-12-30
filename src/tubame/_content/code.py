"""Lossless highlighting with optional adapters for external lexers."""

import io
import json
import keyword
import pprint
import re
import tokenize
from collections.abc import Callable, Iterable, Iterator
from typing import Never

from .._view import Text, View
from ..style import Palette, Span, Style

type Highlighter = Callable[[str], Iterable[Span]]
_KEYWORD = Style(foreground=Palette.primary, bold=True)
_STRING = Style(foreground=Palette.success)
_NUMBER = Style(foreground=Palette.secondary)
_COMMENT = Style(dim=True, italic=True)
_GUTTER = Style(foreground=Palette.muted, dim=True)
_MARKED_GUTTER = Style(foreground=Palette.primary, dim=False)
_MARK = Style(background=Palette.surface, bold=True)
_BREAK = Span("\n")
_JSON = re.compile(r'"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null')


def _python(source: str) -> Iterator[tuple[int, int, Style]]:
    offsets = [0, *(m.end() for m in re.finditer("\n", source))]
    try:
        for item in tokenize.generate_tokens(io.StringIO(source).readline):
            if item.type == tokenize.NAME and keyword.iskeyword(item.string):
                style = _KEYWORD
            elif item.type == tokenize.STRING:
                style = _STRING
            elif item.type == tokenize.NUMBER:
                style = _NUMBER
            elif item.type == tokenize.COMMENT:
                style = _COMMENT
            else:
                continue
            yield offsets[item.start[0] - 1] + item.start[1], offsets[item.end[0] - 1] + item.end[1], style
    except (tokenize.TokenError, SyntaxError, UnicodeError):
        # An incomplete edit still has a literal suffix.
        return


def _json(source: str) -> Iterator[tuple[int, int, Style]]:
    for m in _JSON.finditer(source):
        text = m[0]
        style = _STRING if text.startswith('"') else _KEYWORD if text.isalpha() else _NUMBER
        yield m.start(), m.end(), style


def _highlight(source: str, language: str, highlighter: Highlighter | None) -> Iterator[Span]:
    if highlighter is not None:
        runs = tuple(highlighter(source))
        if "".join(s.text for s in runs) != source:
            raise ValueError("a highlighter must preserve the source text")
        yield from runs
        return
    lexer = {"python": _python, "py": _python, "json": _json}.get(language.lower())
    cursor = 0
    if lexer is not None:
        for start, end, style in lexer(source):
            if cursor < start:
                yield Span(source[cursor:start])
            yield Span(source[start:end], style)
            cursor = end
    yield Span(source[cursor:])


def Code(
    source: str,
    *,
    language: str = "",
    line_numbers: bool = False,
    start_line: int = 1,
    highlight_lines: Iterable[int] = (),
    highlighter: Highlighter | None = None,
    tab_size: int = 4,
) -> View[Never]:
    """Normalize newlines and tabs, then style Python, JSON or custom tokens."""
    if tab_size < 1:
        raise ValueError("expected positive tab size")
    source = source.replace("\r\n", "\n").replace("\r", "\n").expandtabs(tab_size)
    spans = _highlight(source, language, highlighter)
    marked = frozenset(highlight_lines)
    if start_line < 1 or any(i < 1 for i in marked):
        raise ValueError("line numbers must be positive")
    if not line_numbers and not marked:
        return Text("", *spans)
    digits = len(str(start_line + source.count("\n")))
    number = start_line
    result: list[Span] = []

    def add(text: str, style: Style, link: str | None = None) -> None:
        if number in marked:
            style = style.merge(_MARK)
        result.append(Span(text, style, link))

    def gutter() -> None:
        if line_numbers:
            add(f"{number:>{digits}} │ ", _MARKED_GUTTER if number in marked else _GUTTER)

    gutter()
    for span in spans:
        if "\n" not in span.text and number not in marked:
            if span.text:
                result.append(span)
            continue
        for index, part in enumerate(span.text.split("\n")):
            if index:
                result.append(_BREAK)
                number += 1
                gutter()
            if part:
                add(part, span.style, span.link)
    return Text("", *result)


def JSON(value: object, *, indent: int = 2, sort_keys: bool = False) -> View[Never]:
    """Serialize a Python value with standard JSON rules and highlight it."""
    if indent < 0:
        raise ValueError("negative indentation")
    return Code(
        json.dumps(value, indent=indent, sort_keys=sort_keys, ensure_ascii=False, allow_nan=False), language="json"
    )


def Pretty(value: object, *, width: int = 80, depth: int | None = None) -> View[Never]:
    """Format trusted Python values using pprint, preserving dictionary order."""
    if width < 1:
        raise ValueError("expected positive width")
    return Code(pprint.pformat(value, width=width, depth=depth, sort_dicts=False), language="python")
