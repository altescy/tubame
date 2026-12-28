"""Keyed choices with separate focus and application-owned selection."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Never

from ..events import Key, KeyCode
from ..view import FocusGroup, HStack, Pressable, Text, View, VStack


@dataclass(frozen=True, slots=True)
class Choice[T]:
    """A stable focus key, a display label and an application value."""

    key: str
    label: str
    value: T


def _choices[T](choices: Iterable[Choice[T]], selected: T) -> tuple[tuple[Choice[T], ...], int]:
    options = tuple(choices)
    if not options or any(not o.key for o in options) or len({o.key for o in options}) != len(options):
        raise ValueError("choices require nonempty, distinct keys and at least one option")
    if any(o.value == earlier.value for i, o in enumerate(options) for earlier in options[:i]):
        raise ValueError("choice values must be distinct")
    matches = [i for i, o in enumerate(options) if o.value == selected]
    if len(matches) != 1:
        raise ValueError("selection must match exactly one choice")
    return options, matches[0]


def _group[T, M](
    id: str, choices: Iterable[Choice[T]], selected: T, on_change: Callable[[T], M], *, tabs: bool
) -> View[M]:
    options, current = _choices(choices, selected)

    def option(i: int, item: Choice[T]) -> View[T]:
        chosen = i == current

        def display(active: bool) -> View[Never]:
            marker = "> " if active else "  "
            if tabs:
                text = f"[{item.label}]" if chosen else f" {item.label} "
            else:
                text = ("(x) " if chosen else "( ) ") + item.label
            return Text(marker + text).bold(chosen).underline(active)

        return Pressable(item.key, display, on_press=item.value)

    controls = tuple(option(i, o) for i, o in enumerate(options))
    body = HStack(*controls, gap=1) if tabs else VStack(*controls)
    return FocusGroup(id, body).map(on_change)


def RadioGroup[T, M](id: str, choices: Iterable[Choice[T]], selected: T, *, on_change: Callable[[T], M]) -> View[M]:
    """Move focus with arrows and confirm a choice with Enter or Space."""
    return _group(id, choices, selected, on_change, tabs=False)


def Tabs[T, M](id: str, choices: Iterable[Choice[T]], selected: T, *, on_change: Callable[[T], M]) -> View[M]:
    """Render a tab strip. The application renders the corresponding pane."""
    return _group(id, choices, selected, on_change, tabs=True)


def Select[T, M](id: str, choices: Iterable[Choice[T]], selected: T, *, on_change: Callable[[T], M]) -> View[M]:
    """Cycle a compact selector, wrapping at both ends."""
    options, current = _choices(choices, selected)
    previous = options[current - 1].value
    following = options[(current + 1) % len(options)].value

    def display(active: bool) -> View[Never]:
        return Text(("> " if active else "  ") + f"< {options[current].label} >").bold(active)

    return (
        Pressable(id, display, on_press=following)
        .bind(Key(KeyCode.LEFT), previous)
        .bind(Key(KeyCode.UP), previous)
        .bind(Key(KeyCode.RIGHT), following)
        .bind(Key(KeyCode.DOWN), following)
        .bind(Key(KeyCode.HOME), options[0].value)
        .bind(Key(KeyCode.END), options[-1].value)
        .map(on_change)
    )
