"""Focus and activation for arbitrary passive views."""

from collections.abc import Callable, Iterable, Mapping
from typing import Never, TypeGuard

from .._events import Emit, Path
from .._render import geometry as geo
from ..events import Input, Key, KeyCode, Mouse, MouseButton
from ..layout import Stack, frame
from ..style import Span
from .core import RowProjection, View, segment
from .routing import Context, Control, KeyPaths, Reply, Routes, Run

_PRESS_LAYOUT = frame()
_ROW_LAYOUT = Stack("y")


def Pressable[M](id: str, content: View[Never] | Callable[[bool], View[Never]], *, on_press: M) -> View[M]:
    """Give a passive subtree one focus path and one rectangular hit area.

    Static content reverses on focus. A builder receives the focus flag and
    supplies both visual states, including any non-color focus indication.
    """
    path = (segment(id),)

    def project(ctx: Context) -> geo.Tree:
        target = (*ctx.prefix, id)
        active = ctx.focus == target
        if callable(content):
            body = content(active)
        else:
            body = content.reverse() if active else content
        return geo.Tree(_pressable(target, body), () if active else None)

    return _activate(path, project, on_press)


def _pressable(target: Path, body: View[Never]) -> geo.Group:
    return geo.Group(_PRESS_LAYOUT, (body.project(None).root,), target=target)


def _pressed(event: Input) -> bool:
    if isinstance(event, Mouse):
        return event.button == MouseButton.LEFT
    return event.plain and event.value in (KeyCode.ENTER, " ")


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
    content: Callable[[T, bool], View[Never]],
    on_press: Callable[[T], M],
    bindings: Callable[[T], Mapping[Key, M]] | None = None,
) -> View[M]:
    """Stack keyed passive rows with one focus path and press target per item.

    Items and keys are captured once. Pure content builders receive the item
    and focus flag and may run repeatedly or not at all. Optional key bindings
    for the active item precede default activation and ordinary outer bindings.
    Wrap in ScrollView for a line limit and FocusGroup for a navigation scope.
    """
    values, keys = _capture(items, key)
    if not values:
        return View.compose(_ROW_LAYOUT, ())
    paths = KeyPaths.from_keys(keys)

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
            if active:
                selected = (i - start,)
            roots.append(_pressable(target, content(values[i], active)))
        return geo.Tree(geo.Group(_ROW_LAYOUT, tuple(roots)), selected)

    return View(Routes((Run(paths, handle),)), RowProjection(project, len(values)))


def _activate[M](path: tuple[str, ...], project: Callable[[Context], geo.Tree], on_press: M) -> View[M]:
    def handle(event: Input, cursor: int | None) -> Reply[M] | None:
        return Reply(Emit(on_press)) if _pressed(event) else None

    return View(Routes((Control(path, handle),)), project)


def Button[M](id: str, label: str, *, on_press: M) -> View[M]:
    """Activate with Enter, Space or a primary press."""
    single_line(label)
    path = (segment(id),)

    def project(ctx: Context) -> geo.Tree:
        target = (*ctx.prefix, id)
        active = ctx.focus == target
        text = ("> " if active else "  ") + f"[{label}]"
        return geo.Tree(geo.Text((Span(text),), target=target), () if active else None)

    return _activate(path, project, on_press)


def single_line(text: str) -> None:
    if any(ch in text for ch in "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"):
        raise ValueError("controls require single-line text")
