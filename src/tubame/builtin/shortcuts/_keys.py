"""Keyboard policies composed from ordinary bindings and passive views."""

from dataclasses import dataclass
from typing import Never

from tubame.builtin.layout import FitRow
from tubame.core import Group, Key, KeyCode, Palette, Span, Style, Text, View


def _name(key: Key) -> str:
    modifiers = ("Ctrl+" if key.ctrl else "") + ("Alt+" if key.alt else "") + ("Shift+" if key.shift else "")
    match key.value:
        case KeyCode.ESCAPE:
            name = "Esc"
        case KeyCode() as code:
            name = code.name.replace("_", " ").title()
        case " ":
            name = "space"
        case other:
            name = other
    return modifiers + name


@dataclass(frozen=True, slots=True)
class Binding[M]:
    """One keyboard shortcut. An empty label hides the hint; display overrides the key name."""

    key: str | KeyCode | Key
    label: str
    message: M
    display: str | None = None

    @property
    def event(self) -> Key:
        """The normalized key used by View.bind."""
        return self.key if isinstance(self.key, Key) else Key(self.key)

    @property
    def hint(self) -> tuple[str, str]:
        """The visible key and action label."""
        return self.display or _name(self.event), self.label


@dataclass(frozen=True, slots=True, init=False)
class Keymap[M]:
    """An ordered set of bindings for one view. Duplicate normalized keys raise ValueError."""

    bindings: tuple[Binding[M], ...]

    def __init__(self, *bindings: Binding[M]) -> None:
        seen: set[Key] = set()
        for binding in bindings:
            key = binding.event
            if key in seen:
                raise ValueError(f"duplicate binding: {_name(key)}")
            seen.add(key)
        object.__setattr__(self, "bindings", bindings)

    def bind[N](self, view: View[N], *, priority: bool = False) -> View[M | N]:
        """Apply View.bind in order, preserving the view's existing messages and routing."""
        result: View[M | N] = view
        for binding in self.bindings:
            result = result.bind(binding.key, binding.message, priority=priority)
        return result

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        """Labeled shortcuts in declaration order, suitable for ShortcutBar."""
        return tuple(binding.hint for binding in self.bindings if binding.label)


def ShortcutBar(*hints: tuple[str, str], gap: int = 3, keep_last: bool = True) -> View[Never]:
    """A passive FitRow of bold keys and plain labels, with a gap in cells.

    Pass Keymap.hints or your own pairs. Use FitRow directly for custom content.
    """
    key_style = Style(foreground=Palette.primary, bold=True)
    return Group(FitRow(gap, keep_last), *(Text(Span(key, key_style), Span(f" {label}")) for key, label in hints))
