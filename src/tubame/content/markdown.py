"""Small line-oriented Markdown reader. Unsupported constructs remain text."""

import re
from collections.abc import Callable, Iterator
from typing import Never

from ..style import Palette, Span, Style
from ..view import Text, View, VStack
from .code import Code

type MarkdownParser = Callable[[str], View[Never]]
_LINK = Style(foreground=Palette.primary, underline=True)
_INLINE = re.compile(r"`([^`]+)`|\*\*([^*]+)\*\*|\*([^*]+)\*|\[([^\[\]]+)\]\(([^()]+)\)")
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
_HEADING = re.compile(r" {0,3}(#{1,6})[ \t]+(.+)")
_LIST = re.compile(r"( *)([-+*]|\d+[.)])\s+(.+)")


def Link(label: str, url: str) -> View[Never]:
    """Attach an HTTP(S) destination to a visible label for OSC 8 terminals."""
    return Text(Span(label, _LINK, url))


def _inline(line: str) -> Iterator[Span]:
    cursor = 0
    for match in _INLINE.finditer(line):
        if match.start() > cursor:
            yield Span(line[cursor : match.start()])
        if match[1]:
            yield Span(match[1], Style(foreground=Palette.secondary))
        elif match[2]:
            yield Span(match[2], Style(bold=True))
        elif match[3]:
            yield Span(match[3], Style(italic=True))
        else:
            try:
                link = Span(match[4], _LINK, match[5])
            except ValueError:
                yield Span(match[0])
            else:
                yield link
        cursor = match.end()
    yield Span(line[cursor:])


def _blocks(source: str) -> Iterator[View[Never]]:
    lines = iter(source.split("\n"))
    for line in lines:
        if fence := _FENCE.fullmatch(line):
            marker = fence[1]
            language = fence[2].strip().split(maxsplit=1)
            closing = re.compile(r" {0,3}" + re.escape(marker[0]) + "{" + str(len(marker)) + r",}[ \t]*")
            code: list[str] = []
            for content in lines:
                if closing.fullmatch(content):
                    break
                code.append(content)
            yield Code("\n".join(code), language=language[0] if language else "")
        elif heading := _HEADING.fullmatch(line):
            title = re.sub(r"[ \t]+#+[ \t]*$", "", heading[2])
            yield Text("", *_inline(title)).bold().foreground(Palette.primary)
        elif item := _LIST.fullmatch(line):
            bullet = "•" if item[2] in ("-", "+", "*") else item[2]
            yield Text(item[1] + bullet + " ", *_inline(item[3]))
        elif line.startswith(">"):
            yield Text("│ ", *_inline(line[1:].lstrip())).italic()
        else:
            yield Text("", *_inline(line))


def Markdown(source: str, *, parser: MarkdownParser | None = None) -> View[Never]:
    """Render one block per input line, or delegate the whole document to a pure parser."""
    if parser is not None:
        return parser(source)
    normalized = source.replace("\r\n", "\n").replace("\r", "\n").removesuffix("\n")
    return VStack(*_blocks(normalized))
