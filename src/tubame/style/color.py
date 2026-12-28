"""Terminal-independent color values and semantic theme roles."""

from dataclasses import dataclass
from enum import Enum
from typing import ClassVar, assert_never


@dataclass(frozen=True, slots=True)
class Color:
    """A terminal default, palette index or sRGB triple. Channels range from 0 to 255."""

    value: int | tuple[int, int, int] | None
    default: ClassVar["Color"]
    black: ClassVar["Color"]
    red: ClassVar["Color"]
    green: ClassVar["Color"]
    yellow: ClassVar["Color"]
    blue: ClassVar["Color"]
    magenta: ClassVar["Color"]
    cyan: ClassVar["Color"]
    white: ClassVar["Color"]
    bright_black: ClassVar["Color"]
    bright_red: ClassVar["Color"]
    bright_green: ClassVar["Color"]
    bright_yellow: ClassVar["Color"]
    bright_blue: ClassVar["Color"]
    bright_magenta: ClassVar["Color"]
    bright_cyan: ClassVar["Color"]
    bright_white: ClassVar["Color"]

    def __post_init__(self) -> None:
        if self.value is None:
            return
        values = self.value if isinstance(self.value, tuple) else (self.value,)
        if isinstance(self.value, tuple) and len(self.value) != 3:
            raise ValueError("expected three color channels")
        if any(type(v) is not int or not 0 <= v <= 255 for v in values):
            raise ValueError("color components must be integers in 0..255")

    @staticmethod
    def indexed(index: int) -> "Color":
        return Color(index)

    @staticmethod
    def rgb(red: int, green: int, blue: int) -> "Color":
        return Color((red, green, blue))

    @staticmethod
    def hex(value: str) -> "Color":
        """Parse exactly #RRGGBB."""
        if len(value) != 7 or not value.startswith("#") or any(c not in "0123456789abcdefABCDEF" for c in value[1:]):
            raise ValueError("expected #RRGGBB")
        return Color.rgb(int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16))


Color.default = Color(None)
Color.black = Color(0)
Color.red = Color(1)
Color.green = Color(2)
Color.yellow = Color(3)
Color.blue = Color(4)
Color.magenta = Color(5)
Color.cyan = Color(6)
Color.white = Color(7)
Color.bright_black = Color(8)
Color.bright_red = Color(9)
Color.bright_green = Color(10)
Color.bright_yellow = Color(11)
Color.bright_blue = Color(12)
Color.bright_magenta = Color(13)
Color.bright_cyan = Color(14)
Color.bright_white = Color(15)


class Palette(Enum):
    """Late-bound colors, resolved once a view has a theme."""

    foreground = "foreground"
    background = "background"
    surface = "surface"
    primary = "primary"
    secondary = "secondary"
    muted = "muted"
    success = "success"
    warning = "warning"
    error = "error"


type Paint = Color | Palette


@dataclass(frozen=True, slots=True)
class Theme:
    """Semantic colors. Defaults preserve the terminal's base background and text."""

    foreground: Color = Color.default
    background: Color = Color.default
    surface: Color = Color.bright_black
    primary: Color = Color.cyan
    secondary: Color = Color.magenta
    muted: Color = Color.bright_black
    success: Color = Color.green
    warning: Color = Color.yellow
    error: Color = Color.red

    def resolve(self, paint: Paint) -> Color:
        if isinstance(paint, Color):
            return paint
        match paint:
            case Palette.foreground:
                return self.foreground
            case Palette.background:
                return self.background
            case Palette.surface:
                return self.surface
            case Palette.primary:
                return self.primary
            case Palette.secondary:
                return self.secondary
            case Palette.muted:
                return self.muted
            case Palette.success:
                return self.success
            case Palette.warning:
                return self.warning
            case Palette.error:
                return self.error
            case _:
                assert_never(paint)


class ColorDepth(Enum):
    """Session output policy. Monochrome omits all style sequences."""

    MONO = 0
    ANSI16 = 16
    ANSI256 = 256
    TRUECOLOR = 1 << 24
