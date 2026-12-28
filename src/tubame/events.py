"""Terminal-independent, immutable input values."""

from dataclasses import dataclass
from enum import Enum, auto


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

    @property
    def plain(self) -> bool:
        return not (self.ctrl or self.alt or self.shift)


class MouseButton(Enum):
    LEFT = 0
    MIDDLE = 1
    RIGHT = 2
    WHEEL_UP = 64
    WHEEL_DOWN = 65


@dataclass(frozen=True, slots=True)
class Mouse:
    """A press or wheel step at a zero-based viewport position."""

    x: int
    y: int
    button: MouseButton = MouseButton.LEFT
    ctrl: bool = False
    alt: bool = False
    shift: bool = False

    def __post_init__(self) -> None:
        if min(self.x, self.y) < 0:
            raise ValueError("negative mouse coordinate")


type Input = Key | Mouse
