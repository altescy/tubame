"""Small line-oriented Markdown reader. Unsupported constructs remain text."""

import re
from collections.abc import Callable, Iterator
from typing import Never

from tubame.builtin.layout import VStack
from tubame.core import FlexibleText, Palette, Span, Style, Text, View

from ._code import Code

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


def _title(text: str) -> str:
    """Strip a whitespace-delimited closing hash run in one backward pass."""
    trimmed = text.rstrip(" \t")
    head = trimmed.rstrip("#")
    if len(head) < len(trimmed) and head.endswith((" ", "\t")):
        return head.rstrip(" \t")
    return text


def _blocks(source: str, code_block: Callable[[str, str], View[Never]] | None) -> Iterator[View[Never]]:
    # Share small built-in blocks only while parsing this document.
    repeated: dict[tuple[str | None, str], View[Never]] = {}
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
            body = "\n".join(code)
            lang = language[0] if language else ""
            if code_block is not None:
                block = code_block(body, lang)
                if not block.is_passive:
                    raise ValueError("Markdown code_block must return passive content")
                yield block
                continue
        else:
            body, lang = line, None
        key = (lang, body)
        block = repeated.get(key)
        if block is None:
            block = _line(body) if lang is None else Code(body, language=lang)
            if len(repeated) < 128 and len(body) + len(lang or "") <= 1024:
                repeated[key] = block
        yield block


def _line(line: str) -> View[Never]:
    if heading := _HEADING.fullmatch(line):
        title = _title(heading[2])
        level = len(heading[1])
        ink = Style(
            foreground=Palette.primary if level == 1 else Palette.secondary if level == 2 else None,
            bold=True,
            underline=True if level == 1 else None,
        )
        return Text("", *_inline(title)).style(ink)
    elif re.fullmatch(r" {0,3}(-{3,}|\*{3,}|_{3,})[ \t]*", line):
        return FlexibleText(
            lambda width: (Span("─" * width, Style(foreground=Palette.muted, dim=True)),), natural_width=3
        )
    elif item := _LIST.fullmatch(line):
        bullet = "•" if item[2] in ("-", "+", "*") else item[2]
        content = item[3]
        if task := re.fullmatch(r"\[([ xX])\]\s+(.*)", content):
            bullet = "[ ]" if task[1] == " " else "[x]"
            content = task[2]
        accent = Palette.success if bullet == "[x]" else Palette.muted if bullet == "[ ]" else Palette.primary
        return Text(Span(item[1] + bullet + " ", Style(foreground=accent)), *_inline(content))
    elif line.startswith(">"):
        return Text(Span("│ ", Style(foreground=Palette.secondary)), *_inline(line[1:].lstrip())).italic()
    else:
        return Text("", *_inline(line))


def Markdown(
    source: str, *, parser: MarkdownParser | None = None, code_block: Callable[[str, str], View[Never]] | None = None
) -> View[Never]:
    """Render one block per input line, or delegate the whole document to a pure parser."""
    if parser is not None:
        if code_block is not None:
            raise ValueError("choose either a document parser or a fenced code renderer")
        document = parser(source)
        if not document.is_passive:
            raise ValueError("Markdown parser must return passive content")
        return document
    normalized = source.replace("\r\n", "\n").replace("\r", "\n").removesuffix("\n")
    return VStack(*_blocks(normalized, code_block))
