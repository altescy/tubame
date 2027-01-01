"""Field feedback, controlled switches and a scrollable multiline editor."""

from collections.abc import Callable
from enum import Enum
from typing import Never

from tubame.builtin.layout import VStack
from tubame.core import (
    Color,
    ControlState,
    EditableText,
    FocusGroup,
    KeyCode,
    Palette,
    Pressable,
    ScrollView,
    Style,
    Symbols,
    Text,
    View,
)


class ButtonVariant(Enum):
    """Visual emphasis independent of action or focus behavior."""

    primary = "primary"
    secondary = "secondary"
    ghost = "ghost"
    danger = "danger"


def _toggle[M](
    id: str,
    label: str,
    symbols: Symbols | None,
    mark: Callable[[Symbols], str],
    checked: bool,
    on_change: Callable[[bool], M],
) -> View[M]:
    def display(state: ControlState) -> View[Never]:
        return Text(state.theme.marker(state.focused) + mark(symbols or state.theme.symbols) + " " + label)

    return (
        Pressable(id, display, on_press=not checked)
        .style(
            Style(foreground=Palette.success if checked else None), focused=Style(foreground=Palette.primary, bold=True)
        )
        .map(on_change)
    )


def Checkbox[M](
    id: str, label: str, checked: bool, *, on_change: Callable[[bool], M], symbols: Symbols | None = None
) -> View[M]:
    """Propose the opposite value on activation."""
    return _toggle(id, label, symbols, lambda s: s.checked if checked else s.unchecked, checked, on_change)


def Switch[M](
    id: str, label: str, enabled: bool, *, on_change: Callable[[bool], M], symbols: Symbols | None = None
) -> View[M]:
    """Toggle on activation or set an explicit value with Left and Right."""
    return (
        _toggle(id, label, symbols, lambda s: s.enabled if enabled else s.disabled, enabled, bool)
        .bind(KeyCode.LEFT, False)
        .bind(KeyCode.RIGHT, True)
        .map(on_change)
    )


def _field_label(label: str) -> Callable[[ControlState], str]:
    if label and label.splitlines() != [label]:
        raise ValueError("controls require single-line text")
    return lambda state: state.theme.marker(state.focused) + label


def TextArea[M](id: str, value: str, *, on_change: Callable[[str], M], height: int = 5, label: str = "") -> View[M]:
    """Edit LF-separated lines in a fixed-height viewport that follows the caret."""
    return ScrollView(
        EditableText(id, value, on_change=on_change, label=_field_label(label), multiline=True), height=height
    )


def Field[M](label: str, content: View[M], *, hint: str | None = None, error: str | None = None) -> View[M]:
    """Label a control without changing its focus path or emitted messages.

    A nonempty error replaces the hint and carries a visible exclamation
    mark even in monochrome. Absent feedback occupies no terminal lines.
    """
    heading = Text(label).bold()
    if error:
        return VStack(heading, content, Text("! " + error).foreground(Palette.error))
    if hint:
        return VStack(heading, content, Text(hint).dim())
    return VStack(heading, content)


def TextField[M](id: str, value: str, *, on_change: Callable[[str], M], label: str = "") -> View[M]:
    """Edit a single-line string. Enter is available for a submit binding."""
    return EditableText(id, value, on_change=on_change, label=_field_label(label)).style(focused=Style(underline=True))


def Form[S, M = Never](id: str, *children: View[M], on_submit: S, gap: int = 0) -> View[M | S]:
    """Group a vertical form and emit on_submit for otherwise unhandled Enter.

    Prefix control paths with id. Tab may leave the group. The gap counts
    terminal lines. No submission binding is installed without a focus target.
    Validation belongs in update, including for explicit submit buttons.
    """
    body = VStack(*children, gap=gap)
    if not body.has_focus_targets:
        return FocusGroup(id, body)
    return FocusGroup(id, body.bind(KeyCode.ENTER, on_submit))


def Button[M](id: str, label: str, *, on_press: M, variant: ButtonVariant = ButtonVariant.secondary) -> View[M]:
    """Activate with Enter, Space or a primary press. Variants keep a stable footprint."""
    if label and label.splitlines() != [label]:
        raise ValueError("controls require single-line text")
    accent = Palette.error if variant is ButtonVariant.danger else Palette.primary
    solid = variant in (ButtonVariant.primary, ButtonVariant.danger)
    secondary = variant is ButtonVariant.secondary
    caption = f" {label} "
    plain = f"[{label}]" if secondary or solid else caption

    def display(ctx: ControlState) -> View[Never]:
        active = ctx.focused
        resting = secondary and not active
        ink = Color.bright_white if ctx.theme.background == Color.default else Palette.secondary
        style = Style(
            foreground=accent if active or solid else ink if resting else None,
            background=Palette.surface if resting else None,
            bold=True if active or variant is not ButtonVariant.ghost else None,
            reverse=True if solid or active and variant is not ButtonVariant.ghost else None,
            underline=True if active and not secondary else None,
        )
        marker = "-" if ctx.disabled else ctx.theme.symbols.focus if active else " "
        text = marker + (plain if ctx.monochrome else caption) + " " * ctx.theme.control_gap
        return Text(text).style(style)

    return Pressable(id, display, on_press=on_press, hit_area="glyphs")
