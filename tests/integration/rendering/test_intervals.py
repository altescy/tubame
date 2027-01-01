"""Replay the terminal output subset used by row updates against a fresh draw."""

import re
import unicodedata
from random import Random

import pytest

from tubame.core import Cell, Color, ColorDepth, Frame, ResolvedStyle
from tubame.core._terminal.screen import Alternate, InPlace

_TOKEN = re.compile(r"\r|\x1b\[[0-9;]*[ABCHKm]|\x1b\]8;;[^\x1b]*\x1b\\|[^\r\x1b]+")
type Position = tuple[int, int]
type Pixel = tuple[str, str, str]


def replay(data: str, *, full: bool, width: int, height: int) -> dict[Position, Pixel]:
    """Track raw SGR and OSC 8 state, including styled trailing spaces."""
    pixels: dict[Position, Pixel] = {}
    x = y = pos = 0
    style = link = ""
    for match in _TOKEN.finditer(data):
        assert pos == match.start()
        pos = match.end()
        token = match[0]
        if token == "\r":
            x = 0
        elif token.startswith("\x1b]"):
            link = token[5:-2]
        elif token.startswith("\x1b["):
            args = token[2:-1]
            match token[-1]:
                case "m":
                    style = "" if args == "0" else args
                case "H":
                    assert full
                    y, x = (int(v) - 1 for v in (args or "1;1").split(";"))
                case "B":
                    y += int(args)
                case "A":
                    y -= int(args)
                case "C":
                    x += int(args)
                case "K":
                    assert args == "2" and not full and not style and not link
                    pixels = {k: v for k, v in pixels.items() if k[1] != y}
                case _:
                    raise AssertionError(token)
        else:
            for char in token:
                length = 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
                assert 0 <= x and x + length <= width and 0 <= y < height
                for i in range(length):
                    cell = (char if i == 0 else "", style, link)
                    if cell == (" ", "", ""):
                        pixels.pop((x + i, y), None)
                    else:
                        pixels[x + i, y] = cell
                x += length
    assert pos == len(data)
    assert (x, y, style, link) == (0, 0, "", "")
    return pixels


@pytest.mark.parametrize("full", [False, True])
@pytest.mark.parametrize("depth", list(ColorDepth))
def test_interval_replay(full: bool, depth: ColorDepth) -> None:
    rng = Random(641)
    surface = Alternate() if full else InPlace(True)
    width = 46
    normal = ResolvedStyle()
    highlight = ResolvedStyle(foreground=Color.red, background=Color.blue, underline=True)
    url = "https://example.org/"

    def make(seed: int) -> Frame:
        rows: list[tuple[Cell, ...]] = []
        for y in range(4 if full else rng.randrange(1, 5)):
            cells: list[Cell] = []
            for x in range(width // 2):
                if (x + y + seed) % 7:
                    cells.extend((Cell("."), Cell(".")))
                    continue
                style = rng.choice((normal, highlight))
                link = rng.choice((None, url + "a", url + "b"))
                if rng.randrange(2):
                    cells.extend((Cell(rng.choice("日界"), style, 2, link), Cell("", style, 0, link)))
                else:
                    cells.extend((Cell(rng.choice(" x"), style, 1, link), Cell(" ", style)))
            rows.append(tuple(cells))
        return tuple(rows)

    old = make(0)
    for i in range(60):
        new = make(i // 3)
        initial = surface.render(None, old, depth)
        patch = surface.render(old, new, depth)
        expected = surface.render(None, new, depth)
        assert replay(initial + patch, full=full, width=width, height=4) == replay(
            expected, full=full, width=width, height=4
        )
        old = new
