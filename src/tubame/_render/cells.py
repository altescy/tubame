"""One normalization and cell-width policy for text, controls and frame titles."""

import re
import unicodedata as ud
from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Literal

from ..layout import Proposal
from ..style import Span, Style
from .grapheme import boundaries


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


# In a string made entirely of these characters, every code point is a
# complete NFC grapheme. Characters below U+3000 are narrow; the rest are wide.
# Exclude controls, combining kana marks, variation selectors and Jamo.
SIMPLE = re.compile(
    r"[ -~\u00a0-\u00ac\u00ae-\u00ff\u2500-\u259f"
    r"\u3000-\u3029\u3030-\u303e\u3041-\u3096\u309b-\u30ff"
    r"\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7a3\uff01-\uff60]+"
)


def _simple(text: str) -> bool:
    # A clipped view may consume only a few glyphs of a very long line.
    return len(text) <= 4096 and SIMPLE.fullmatch(text) is not None


def glyphs(s: str) -> Iterator[tuple[str, Literal[0, 1, 2]]]:
    """Render a cluster atomically; never pass terminal controls through."""
    if s.isascii():
        for ch in s:
            yield ch if " " <= ch <= "~" else "?", 1
        return
    if _simple(s):
        for ch in s:
            yield ch, 1 if ch < "\u3000" else 2
        return
    # Reuse normalization only after segmentation, and only within this input.
    recent: dict[str, tuple[str, Literal[0, 1, 2]]] = {}
    for start, end in pairwise(boundaries(s)):
        if end == start + 1 and " " <= s[start] <= "~":
            yield s[start], 1
        else:
            source = s[start:end]
            glyph = recent.get(source)
            if glyph is None:
                glyph = cluster_glyph(source)
                if len(recent) < 128 and len(source) <= 16:
                    recent[source] = glyph
            yield glyph


def cluster_glyph(source: str) -> tuple[str, Literal[0, 1, 2]]:
    cluster = ud.normalize("NFC", source)
    ch = cluster[0]
    cat = ud.category(ch)
    if cat.startswith("C") or cat in ("Zl", "Zp"):
        return "?", 1
    elif cat in ("Mn", "Me"):
        return cluster, 0
    else:
        # Only the joiner and emoji tag sequences are safe format
        # characters here. Other controls form their own grapheme.
        wide = (
            ud.east_asian_width(ch) in "WF"
            or "\ufe0f" in cluster
            or "\u20e3" in cluster
            or (len(cluster) > 1 and "\U0001f1e6" <= ch <= "\U0001f1ff")
        )
        return cluster, 2 if wide else 1


def _aligned(spans: tuple[Span, ...]) -> Iterator[Span]:
    """Move a style boundary inside a grapheme to its trailing edge."""
    if len(spans) < 2 or all(span.text.isascii() for span in spans):
        yield from spans
        return
    text = "".join(span.text for span in spans)
    if _simple(text):
        yield from spans
        return
    stops = boundaries(text)
    start = end = boundary = 0
    for span in spans:
        previous = end
        end += len(span.text)
        while boundary < end:
            boundary = next(stops)
        if start < boundary:
            if start == previous and boundary == end:
                yield span
            else:
                yield replace(span, text=text[start:boundary])
            start = boundary


def columns(line: Line) -> int:
    return sum(g.width for g in line)


def wrap(spans: tuple[Span, ...], p: Proposal, *, isolated: bool = False) -> tuple[Line, ...]:
    """Wrap across span boundaries. Combining marks keep the base glyph's style."""
    if p.width == 0 or p.height == 0:
        return ()
    lines: list[Line] = []
    row: list[Glyph] = []
    col = 0
    # Other plain glyphs are shared only within this wrap, with bounded scratch space.
    repeated: dict[str, Glyph] = {}
    for span in spans if isolated else _aligned(spans):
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
                    if row and not isolated:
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
