"""Terminal-independent color values and semantic theme roles."""

import unicodedata
from dataclasses import dataclass, field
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
        """Select a terminal palette index in 0..255."""
        return Color(index)

    @staticmethod
    def rgb(red: int, green: int, blue: int) -> "Color":
        """Build an sRGB color from three integer channels in 0..255."""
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
    selection = "selection"
    on_selection = "on_selection"


type Paint = Color | Palette


class Border(Enum):
    """Corner, horizontal and vertical glyphs for a one-cell border."""

    ascii = "++++-|"
    light = "┌┐└┘─│"
    rounded = "╭╮╰╯─│"
    heavy = "┏┓┗┛━┃"
    double = "╔╗╚╝═║"


@dataclass(frozen=True, slots=True, kw_only=True)
class Symbols:
    """Shared indicators, rules, progress glyphs and panel borders."""

    checked: str = "✓"
    unchecked: str = "○"
    selected: str = "◉"
    unselected: str = "○"
    enabled: str = "● ON "
    disabled: str = "○ OFF"
    expanded: str = "▾"
    collapsed: str = "▸"
    previous: str = "‹"
    following: str = "›"

    focus: str = "›"
    rule: str = "─"
    fill: str = "█"
    track: str = "░"
    panel: Border = Border.rounded
    marked: str = "✓"

    def __post_init__(self) -> None:
        for glyph in (self.focus, self.rule, self.fill, self.track, self.marked):
            if (
                len(glyph) != 1
                or not glyph.isprintable()
                or unicodedata.east_asian_width(glyph) in ("W", "F")
                or unicodedata.category(glyph).startswith("M")
            ):
                raise ValueError("focus, rule, fill, track and marked require a single narrow character")
        for mark in (
            self.checked,
            self.unchecked,
            self.selected,
            self.unselected,
            self.enabled,
            self.disabled,
            self.expanded,
            self.collapsed,
            self.previous,
            self.following,
        ):
            if not mark or not mark.isprintable():
                raise ValueError("symbols must be nonempty printable strings")

    @classmethod
    def ascii(cls) -> "Symbols":
        """Use portable ASCII for the control marks."""
        return cls(
            checked="[x]",
            unchecked="[ ]",
            selected="(x)",
            unselected="( )",
            enabled="[ ON]",
            disabled="[OFF]",
            expanded="-",
            collapsed="+",
            previous="<",
            following=">",
            focus=">",
            rule="-",
            fill="=",
            track=".",
            panel=Border.ascii,
            marked="*",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Theme:
    """Immutable palette, marks and control spacing for a view snapshot."""

    foreground: Color = Color.default
    background: Color = Color.default
    surface: Color = Color.bright_black
    primary: Color = Color.cyan
    secondary: Color = Color.magenta
    muted: Color = Color.bright_black
    success: Color = Color.green
    warning: Color = Color.yellow
    error: Color = Color.red
    selection: Color = Color.blue
    on_selection: Color = Color.white

    symbols: Symbols = field(default_factory=Symbols)
    control_gap: int = 1

    def __post_init__(self) -> None:
        if type(self.control_gap) is not int or self.control_gap < 0:
            raise ValueError("control_gap must be a nonnegative integer")

    def marker(self, focused: bool) -> str:
        """Reserve one cell for focus, followed by the shared control gap."""
        return (self.symbols.focus if focused else " ") + " " * self.control_gap

    @classmethod
    def dark(cls) -> "Theme":
        """Cool ink and mint accents on a dark slate canvas."""
        return cls(
            foreground=Color.hex("#E2E8F0"),
            background=Color.hex("#101722"),
            surface=Color.hex("#233247"),
            primary=Color.hex("#5EEAD4"),
            secondary=Color.hex("#C4B5FD"),
            muted=Color.hex("#94A3B8"),
            success=Color.hex("#5BE571"),
            warning=Color.hex("#FCD34D"),
            error=Color.hex("#FF5969"),
            selection=Color.hex("#155E75"),
            on_selection=Color.hex("#F0FDFA"),
        )

    @classmethod
    def light(cls) -> "Theme":
        """Deep teal accents and dark text on a light canvas."""
        return cls(
            foreground=Color.hex("#172133"),
            background=Color.hex("#F8FAFC"),
            surface=Color.hex("#E2E8F0"),
            primary=Color.hex("#0F766E"),
            secondary=Color.hex("#6D28D9"),
            muted=Color.hex("#475569"),
            success=Color.hex("#166534"),
            warning=Color.hex("#92400E"),
            error=Color.hex("#BE123C"),
            selection=Color.hex("#99F6E4"),
            on_selection=Color.hex("#102D2A"),
        )

    def resolve(self, paint: Paint) -> Color:
        """Resolve a palette role, preserving explicit terminal colors."""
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
            case Palette.selection:
                return self.selection
            case Palette.on_selection:
                return self.on_selection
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
