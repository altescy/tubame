"""One normalization and cell-width policy for text, controls and frame titles."""

import unicodedata as ud
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Literal

from ..layout import Proposal
from ..style import Span, Style


@dataclass(frozen=True, slots=True)
class Glyph:
    text: str
    width: Literal[1, 2]
    style: Style
    link: str | None = None


type Line = tuple[Glyph, ...]


# These glyphs never retain user text, styles or links. Combining marks
# replace a row entry, so sharing immutable base glyphs is safe.
_DEFAULT = Span("").style
_ASCII = {chr(i): Glyph(chr(i), 1, _DEFAULT) for i in range(32, 127)}


def glyphs(s: str) -> Iterator[tuple[str, Literal[0, 1, 2]]]:
    for ch in ud.normalize("NFC", s):
        cat = ud.category(ch)
        if cat.startswith("C") or cat in ("Zl", "Zp"):
            ch = "?"
        yield ch, 0 if cat in ("Mn", "Me") else 2 if ud.east_asian_width(ch) in "WF" else 1


def columns(line: Line) -> int:
    return sum(g.width for g in line)


def wrap(spans: tuple[Span, ...], p: Proposal) -> tuple[Line, ...]:
    """Wrap across span boundaries. Combining marks keep the base glyph's style."""
    if p.width == 0 or p.height == 0:
        return ()
    lines: list[Line] = []
    row: list[Glyph] = []
    col = 0
    # Other plain glyphs are shared only within this wrap, with bounded scratch space.
    repeated: dict[str, Glyph] = {}
    for span in spans:
        plain = span.link is None and span.style is _DEFAULT
        for i, source in enumerate(span.text.split("\n")):
            if i:
                lines.append(tuple(row))
                if len(lines) == p.height:
                    return tuple(lines)
                row, col = [], 0
            ascii_run = plain and source.isascii()
            if ascii_run and p.width is not None and p.height is not None:
                # Every ASCII character consumes one cell, even after sanitization.
                # Keep one overflow character to trigger the ordinary height limit.
                source = source[: (p.height - len(lines)) * p.width - col + 1]
            if ascii_run and source.isprintable():
                # A complete row is committed only when another glyph arrives.
                # A following span may still start with a combining mark.
                start = 0
                while start < len(source):
                    if col == p.width:
                        lines.append(tuple(row))
                        if len(lines) == p.height:
                            return tuple(lines)
                        row, col = [], 0
                    stop = len(source) if p.width is None else min(len(source), start + p.width - col)
                    row.extend(map(_ASCII.__getitem__, source[start:stop]))
                    col += stop - start
                    start = stop
                continue
            for ch, width in glyphs(source):
                if width == 0:
                    if row:
                        row[-1] = replace(row[-1], text=ud.normalize("NFC", row[-1].text + ch))
                    continue
                if p.width is not None and width > p.width:
                    ch, width = "?", 1
                if p.width is not None and col + width > p.width:
                    lines.append(tuple(row))
                    if len(lines) == p.height:
                        return tuple(lines)
                    row, col = [], 0
                if plain and ch.isascii():
                    row.append(_ASCII[ch])
                elif plain and len(repeated) < 128:
                    glyph = repeated.get(ch)
                    if glyph is None:
                        glyph = repeated[ch] = Glyph(ch, width, _DEFAULT)
                    row.append(glyph)
                else:
                    row.append(Glyph(ch, width, span.style, span.link))
                col += width
    lines.append(tuple(row))
    return tuple(lines)
