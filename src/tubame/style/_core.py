"""Partial styles compose before colors are resolved for a snapshot."""

from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from ._color import Color, Paint, Theme


class ButtonVariant(Enum):
    """Visual emphasis independent of action or focus behavior."""

    primary = "primary"
    secondary = "secondary"
    ghost = "ghost"
    danger = "danger"


@dataclass(frozen=True, slots=True, kw_only=True)
class Style:
    """None inherits. False and Color.default explicitly clear inherited attributes."""

    foreground: Paint | None = None
    background: Paint | None = None
    bold: bool | None = None
    dim: bool | None = None
    italic: bool | None = None
    underline: bool | None = None
    reverse: bool | None = None

    def merge(self, other: "Style") -> "Style":
        """Apply the specified fields of other, keeping all remaining fields."""
        return Style(
            foreground=self.foreground if other.foreground is None else other.foreground,
            background=self.background if other.background is None else other.background,
            bold=self.bold if other.bold is None else other.bold,
            dim=self.dim if other.dim is None else other.dim,
            italic=self.italic if other.italic is None else other.italic,
            underline=self.underline if other.underline is None else other.underline,
            reverse=self.reverse if other.reverse is None else other.reverse,
        )

    def resolve(self, theme: Theme) -> "ResolvedStyle":
        """Resolve semantic roles without consulting terminal capabilities."""
        return ResolvedStyle(
            foreground=theme.resolve(self.foreground) if self.foreground is not None else theme.foreground,
            background=theme.resolve(self.background) if self.background is not None else theme.background,
            bold=bool(self.bold),
            dim=bool(self.dim),
            italic=bool(self.italic),
            underline=bool(self.underline),
            reverse=bool(self.reverse),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ResolvedStyle:
    """The complete appearance of a cell before terminal color reduction."""

    foreground: Color = Color.default
    background: Color = Color.default
    bold: bool = False
    dim: bool = False
    italic: bool = False
    underline: bool = False
    reverse: bool = False


@lru_cache(maxsize=256)
def _validate_link(url: str) -> None:
    if len(url) > 2048 or not url.isascii() or not url.isprintable() or " " in url or "\\" in url:
        raise ValueError("expected a printable ASCII URL without spaces")
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None:
        raise ValueError("expected an absolute HTTP(S) URL without credentials")
    # Accessing the port also validates its syntax and range.
    _ = parsed.port


@dataclass(frozen=True, slots=True)
class Span:
    """An immutable run of text with local style overrides."""

    text: str
    style: Style = Style()
    link: str | None = None

    def __post_init__(self) -> None:
        if self.link is not None:
            _validate_link(self.link)


@dataclass(frozen=True, slots=True)
class Cell:
    """One screen position. A wide glyph owns the following width-zero cell."""

    text: str = " "
    style: ResolvedStyle = ResolvedStyle()
    width: Literal[0, 1, 2] = 1
    link: str | None = None

    def __post_init__(self) -> None:
        if self.link is not None:
            _validate_link(self.link)


type Row = tuple[Cell, ...]
type Frame = tuple[Row, ...]
