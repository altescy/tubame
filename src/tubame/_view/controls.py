"""Focus and activation for arbitrary passive views."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Literal, Never, TypeGuard

from .._events import Emit
from .._input import FocusPath, Input, Key, KeyCode, Mouse, MouseButton
from .._render import geometry as geo
from ..layout import Stack, frame
from ..style import Theme
from .core import RowProjection, View, compose, segment
from .core import project as project_view
from .routing import Context, Control, KeyPaths, Reply, Routes, Run

_PRESS_LAYOUT = frame()
_ROW_LAYOUT = Stack("y")


@dataclass(frozen=True, slots=True)
class ControlState:
    """Presentation inputs for a pressable, independent of application selection."""

    focused: bool
    disabled: bool
    monochrome: bool
    theme: Theme


def Pressable[M](
    id: str,
    content: View[Never] | Callable[[ControlState], View[Never]],
    *,
    on_press: M,
    hit_area: Literal["rectangle", "glyphs"] = "rectangle",
) -> View[M]:
    """Give a passive subtree one focus path and one hit area.

    Static content reverses on focus. Use glyphs for a styled Text label only.
    A builder receives immutable presentation state and supplies both visual
    states, including any non-color focus indication.
    """
    if hit_area not in ("rectangle", "glyphs"):
        raise ValueError("unknown hit area")
    path = (segment(id),)
    if not callable(content) and not content.is_passive:
        raise ValueError(f"Pressable {path!r} requires passive content")

    def project(ctx: Context) -> geo.Tree:
        target = (*ctx.prefix, id)
        active = ctx.focus == target
        if callable(content):
            body = content(ControlState(active, ctx.disabled, ctx.monochrome, ctx.theme))
            if not body.is_passive:
                raise ValueError(f"Pressable {target!r} requires passive content")
        else:
            body = content.reverse() if active else content
        if hit_area == "glyphs":
            root = project_view(body, None, theme=ctx.theme).root
            if not isinstance(root, geo.Text):
                raise ValueError("glyph hit areas require Text content")
            node = replace(root, target=target)
        else:
            node = _pressable(target, body, ctx.theme)
        return geo.Tree(node, () if ctx.reveal == target else None)

    return _activate(path, project, on_press)


def _pressable(target: FocusPath, body: View[Never], theme: Theme) -> geo.Group:
    return geo.Group(_PRESS_LAYOUT, (project_view(body, None, theme=theme).root,), target=target)


def _pressed(event: Input) -> bool:
    if isinstance(event, Mouse):
        return event.button == MouseButton.LEFT
    return isinstance(event, Key) and event.plain and event.value in (KeyCode.ENTER, " ")


def _plain_tuple[T](items: Iterable[T]) -> TypeGuard[tuple[T, ...]]:
    return type(items) is tuple


def _capture[T](items: Iterable[T], key: Callable[[T], str]) -> tuple[tuple[T, ...], tuple[str, ...]]:
    """Validate each ID before requesting the next item from a one-shot iterable."""
    if _plain_tuple(items):
        return items, tuple(segment(key(item)) for item in items)
    values: list[T] = []
    keys: list[str] = []
    for item in items:
        keys.append(segment(key(item)))
        values.append(item)
    return tuple(values), tuple(keys)


def PressableRows[T, M](
    items: Iterable[T],
    *,
    key: Callable[[T], str],
    content: Callable[[T, ControlState], View[Never]],
    on_press: Callable[[T], M],
    bindings: Callable[[T], Mapping[Key, M]] | None = None,
) -> View[M]:
    """Stack keyed passive rows with one focus path and press target per item.

    Items and keys are captured once. Pure content builders receive the item
    and presentation state and may run repeatedly or not at all. Optional key bindings
    for the active item precede default activation and ordinary outer bindings.
    Wrap in ScrollView for a line limit and FocusGroup for a navigation scope.
    """
    values, keys = _capture(items, key)
    if not values:
        return compose(_ROW_LAYOUT, ())
    paths = KeyPaths.from_keys(keys)
    token = object()

    def handle(index: int, event: Input, cursor: int | None) -> Reply[M] | None:
        item = values[index]
        if bindings is not None and isinstance(event, Key):
            actions = bindings(item)
            if event in actions:
                return Reply(Emit(actions[event]), cursor)
        if _pressed(event):
            return Reply(Emit(on_press(item)))
        return None

    def project(ctx: Context, start: int, stop: int | None) -> geo.Tree:
        end = len(values) if stop is None else min(stop, len(values))
        roots: list[geo.Group] = []
        selected = None
        for i in range(start, end):
            target = (*ctx.prefix, paths.keys[i])
            active = ctx.focus == target
            if ctx.reveal == target:
                selected = (i - start,)
            cache = ctx.projections
            key = (token, ctx.prefix, i, active, ctx.monochrome)
            if cache is not None and (cached := cache.lookup(key)) is not None:
                assert isinstance(cached, geo.Group)
                roots.append(cached)
                cache.record(key, cached)
                continue
            body = content(values[i], ControlState(active, ctx.disabled, ctx.monochrome, ctx.theme))
            if not body.is_passive:
                raise ValueError(f"PressableRows {target!r} requires passive content")
            roots.append(_pressable(target, body, ctx.theme))
            if cache is not None:
                cache.record(key, roots[-1])
        return geo.Tree(geo.Group(_ROW_LAYOUT, tuple(roots)), selected)

    return View(Routes((Run(paths, handle),)), RowProjection(project, len(values), direct=True))


def _activate[M](path: tuple[str, ...], project: Callable[[Context], geo.Tree], on_press: M) -> View[M]:
    def handle(event: Input, cursor: int | None, anchor: int | None) -> Reply[M] | None:
        return Reply(Emit(on_press)) if _pressed(event) else None

    return View(Routes((Control(path, handle),)), project)
