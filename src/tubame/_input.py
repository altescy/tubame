"""Terminal-independent, immutable input values."""

from dataclasses import KW_ONLY, dataclass
from enum import Enum, auto

type FocusPath = tuple[str, ...]


class KeyCode(Enum):
    ENTER = auto()
    TAB = auto()
    ESCAPE = auto()
    BACKSPACE = auto()
    DELETE = auto()
    LEFT = auto()
    RIGHT = auto()
    UP = auto()
    DOWN = auto()
    HOME = auto()
    END = auto()
    PAGE_UP = auto()
    PAGE_DOWN = auto()


_SPECIAL = {
    "\r": KeyCode.ENTER,
    "\n": KeyCode.ENTER,
    "\t": KeyCode.TAB,
    "\x1b": KeyCode.ESCAPE,
    "\b": KeyCode.BACKSPACE,
    "\x7f": KeyCode.BACKSPACE,
}


@dataclass(frozen=True, slots=True)
class Key:
    """A printable character or a named key with explicit modifiers."""

    value: str | KeyCode
    _: KW_ONLY
    ctrl: bool = False
    alt: bool = False
    shift: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.value, str):
            if len(self.value) != 1:
                raise ValueError("expected one decoded character")
            if self.value in _SPECIAL:
                object.__setattr__(self, "value", _SPECIAL[self.value])
            elif 1 <= ord(self.value) <= 26:
                object.__setattr__(self, "value", chr(ord(self.value) + 96))
                object.__setattr__(self, "ctrl", True)
        elif type(self.value) is not KeyCode:
            raise TypeError("key value must be a character or KeyCode")

    @property
    def plain(self) -> bool:
        """Whether the event has no modifier flags."""
        return not (self.ctrl or self.alt or self.shift)


def normalize_key(key: str | KeyCode | Key) -> Key:
    """Canonicalize a public key argument once, before dispatch or registration."""
    return key if isinstance(key, Key) else Key(key)


class MouseButton(Enum):
    LEFT = 0
    MIDDLE = 1
    RIGHT = 2
    WHEEL_UP = 64
    WHEEL_DOWN = 65


@dataclass(frozen=True, slots=True)
class Mouse:
    """A press, primary drag, primary release or wheel step at a zero-based viewport position."""

    x: int
    y: int
    button: MouseButton = MouseButton.LEFT
    _: KW_ONLY
    ctrl: bool = False
    alt: bool = False
    shift: bool = False

    drag: bool = False
    release: bool = False

    def __post_init__(self) -> None:
        if self.release and (self.drag or self.button != MouseButton.LEFT):
            raise ValueError("expected a primary release without motion")
        if self.drag and self.button != MouseButton.LEFT:
            raise ValueError("only primary button drags are supported")
        if min(self.x, self.y) < 0:
            raise ValueError("negative mouse coordinate")


@dataclass(frozen=True, slots=True)
class Paste:
    """A literal bracketed paste, delivered as a single editor action."""

    text: str


type Input = Key | Mouse | Paste
