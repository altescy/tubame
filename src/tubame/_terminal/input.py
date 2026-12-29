"""Bounded incremental UTF-8, CSI, SS3 and SGR mouse decoding."""

import codecs
import re
from typing import Literal

from .._input import Input, Key, KeyCode, Mouse, MouseButton, Paste

_MAX_PASTE = 65536
_PASTE_END = "\x1b[201~"
_FINAL = {
    "A": KeyCode.UP,
    "B": KeyCode.DOWN,
    "C": KeyCode.RIGHT,
    "D": KeyCode.LEFT,
    "H": KeyCode.HOME,
    "F": KeyCode.END,
}
_TILDE = {
    "1": KeyCode.HOME,
    "3": KeyCode.DELETE,
    "4": KeyCode.END,
    "5": KeyCode.PAGE_UP,
    "6": KeyCode.PAGE_DOWN,
    "7": KeyCode.HOME,
    "8": KeyCode.END,
}


def sequence(raw: str) -> Input | None:
    if raw == "[Z":
        return Key(KeyCode.TAB, shift=True)
    mouse = re.fullmatch(r"\[<([0-9]+);([0-9]+);([0-9]+)[Mm]", raw)
    if mouse:
        flags, x, y = map(int, mouse.groups())
        if not x or not y or flags & ~(4 | 8 | 16) not in (0, 1, 2, 32, 64, 65):
            return None
        release = raw.endswith("m")
        if release and flags & ~(4 | 8 | 16):
            return None
        return Mouse(
            x - 1,
            y - 1,
            MouseButton(flags & ~60),
            release=release,
            drag=bool(flags & 32),
            ctrl=bool(flags & 16),
            alt=bool(flags & 8),
            shift=bool(flags & 4),
        )
    params = raw[1:-1].split(";")
    if len(params) > 2 or len(params) == 2 and params[1] not in tuple("12345678"):
        return None
    flags = int(params[1]) - 1 if len(params) == 2 else 0
    if raw[-1] == "~":
        code = _TILDE.get(params[0])
    elif params[0] in ("", "1"):
        code = _FINAL.get(raw[-1])
    else:
        return None
    return Key(code, ctrl=bool(flags & 4), alt=bool(flags & 2), shift=bool(flags & 1)) if code else None


class Decoder:
    """Keep paste payloads separate from commands, even across split reads."""

    def __init__(self) -> None:
        self._paste: list[str] = []
        self._utf8 = codecs.getincrementaldecoder("utf-8")("replace")
        self._mode: Literal["text", "escape", "sequence", "paste", "discard"] = "text"
        self._prefix = ""

    @property
    def waiting(self) -> bool:
        return self._mode in ("escape", "sequence", "discard")

    def expire(self) -> Key | None:
        event = Key(KeyCode.ESCAPE) if self._mode == "escape" else None
        if self.waiting:
            self._mode = "text"
            self._prefix = ""
        return event

    def feed(self, data: bytes) -> list[Input]:
        result: list[Input] = []
        for ch in self._utf8.decode(data):
            if self._mode == "paste":
                self._prefix = (self._prefix + ch)[-len(_PASTE_END) :]
                if len(self._paste) <= _MAX_PASTE + len(_PASTE_END):
                    self._paste.append(ch)
                if self._prefix == _PASTE_END:
                    if len(self._paste) <= _MAX_PASTE + len(_PASTE_END):
                        result.append(Paste("".join(self._paste[: -len(_PASTE_END)])))
                    self._paste.clear()
                    self._prefix = ""
                    self._mode = "text"
            elif ch == "\x1b":
                if self._mode == "escape":
                    result.append(Key(KeyCode.ESCAPE))
                self._mode = "escape"
                self._prefix = ""
            elif self._mode == "escape":
                if ch in ("[", "O"):
                    self._mode = "sequence"
                    self._prefix = ch
                else:
                    self._mode = "text"
                    result.append(Key(ch, alt=True))
            elif self._mode in ("sequence", "discard"):
                if "@" <= ch <= "~":
                    raw = self._prefix + ch
                    if self._mode == "sequence" and (event := sequence(raw)) is not None:
                        result.append(event)
                    self._mode = "paste" if raw == "[200~" else "text"
                    self._prefix = ""
                elif len(self._prefix) < 48:
                    self._prefix += ch
                else:
                    self._mode = "discard"
            else:
                result.append(Key(ch))
        return result
