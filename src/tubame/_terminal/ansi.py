"""Terminal capability policy, xterm color reduction and self-contained SGR runs."""

from collections.abc import Mapping
from functools import lru_cache

from ..style import Color, ColorDepth, ResolvedStyle, Row

type RGB = tuple[int, int, int]
_BASE: tuple[RGB, ...] = (
    (0, 0, 0),
    (128, 0, 0),
    (0, 128, 0),
    (128, 128, 0),
    (0, 0, 128),
    (128, 0, 128),
    (0, 128, 128),
    (192, 192, 192),
    (128, 128, 128),
    (255, 0, 0),
    (0, 255, 0),
    (255, 255, 0),
    (0, 0, 255),
    (255, 0, 255),
    (0, 255, 255),
    (255, 255, 255),
)
_LEVELS = (0, 95, 135, 175, 215, 255)
_TABLE: tuple[RGB, ...] = (
    _BASE
    + tuple((r, g, b) for r in _LEVELS for g in _LEVELS for b in _LEVELS)
    + tuple((v, v, v) for v in range(8, 239, 10))
)
_RESET = "\x1b[0m"


def detect(env: Mapping[str, str], requested: ColorDepth | None = None) -> ColorDepth:
    """Respect NO_COLOR even when an application requested a specific depth."""
    term = env.get("TERM", "").lower()
    if env.get("NO_COLOR") or term == "dumb":
        return ColorDepth.MONO
    if requested is not None:
        return requested
    if env.get("COLORTERM", "").lower() in ("truecolor", "24bit") or term.endswith("-direct"):
        return ColorDepth.TRUECOLOR
    return ColorDepth.ANSI256 if "256color" in term else ColorDepth.ANSI16


def _nearest(rgb: RGB, depth: ColorDepth) -> int:
    candidates = range(16) if depth == ColorDepth.ANSI16 else range(16, 256)

    def distance(i: int) -> int:
        return sum((a - b) ** 2 for a, b in zip(_TABLE[i], rgb, strict=True))

    return min(candidates, key=distance)


def _color(color: Color, depth: ColorDepth, *, background: bool) -> list[str]:
    value = color.value
    if value is None:
        return []
    prefix = "48" if background else "38"
    if isinstance(value, tuple):
        if depth == ColorDepth.TRUECOLOR:
            return [prefix, "2", *map(str, value)]
        value = _nearest(value, depth)
    if value >= 16 and depth == ColorDepth.ANSI16:
        value = _nearest(_TABLE[value], depth)
    if value < 16:
        return [str((40 if background else 30) + value % 8 + (60 if value >= 8 else 0))]
    return [prefix, "5", str(value)]


@lru_cache(maxsize=512)
def sgr(style: ResolvedStyle, depth: ColorDepth) -> str:
    """Encode a resolved style relative to default rendition."""
    if depth == ColorDepth.MONO:
        return ""
    codes = [
        code
        for enabled, code in (
            (style.bold, "1"),
            (style.dim, "2"),
            (style.italic, "3"),
            (style.underline, "4"),
            (style.reverse, "7"),
        )
        if enabled
    ]
    codes.extend(_color(style.foreground, depth, background=False))
    codes.extend(_color(style.background, depth, background=True))
    return "\x1b[" + ";".join(codes) + "m" if codes else ""


def encode(row: Row, depth: ColorDepth) -> str:
    """Emit one run per effective style and leave no attributes active."""
    return encode_runs([("", row)], depth)


def encode_runs(runs: list[tuple[str, Row]], depth: ColorDepth) -> str:
    """Keep rendition across cursor moves, closing links before each jump."""
    parts: list[str] = []
    active = ""
    previous: ResolvedStyle | None = None
    close = "\x1b]8;;\x1b\\"
    mono = depth == ColorDepth.MONO
    for move, cells in runs:
        parts.append(move)
        link: str | None = None
        for cell in cells:
            if not cell.width:
                continue
            url = None if mono else cell.link
            if url != link:
                if link is not None:
                    parts.append(close)
                if url is not None:
                    parts.append(f"\x1b]8;;{url}\x1b\\")
                link = url
            if cell.style is not previous:
                previous = cell.style
                target = sgr(previous, depth)
                if target != active:
                    if active:
                        parts.append(_RESET)
                    parts.append(target)
                    active = target
            parts.append(cell.text)
        if link is not None:
            parts.append(close)
    if active:
        parts.append(_RESET)
    return "".join(parts)
