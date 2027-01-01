"""Tables with a fixed header and a selectable, vertically scrolling body."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Never

from tubame.builtin.layout import Grid, HStack, VStack
from tubame.core import Palette, Text, View

from ._lists import ListView, row_prefix


@dataclass(frozen=True, slots=True)
class Column[T]:
    """One header and a pure function for building cells on demand during projection."""

    title: str
    cell: Callable[[T], View[Never]]


def Table[T, M](
    id: str,
    items: Iterable[T],
    *,
    columns: Iterable[Column[T]],
    key: Callable[[T], str],
    on_select: Callable[[T], M],
    selected_keys: frozenset[str] | None = None,
    empty: View[Never] | None = None,
    height: int | None = None,
    gap: int = 1,
) -> View[M]:
    """Divide the width equally. Height limits body lines, including empty content.

    Keep the header above an empty body. Pass selected_keys to reserve
    a mark column aligned with the body, even when no keys are selected."""
    fields = tuple(columns)
    if not fields:
        raise ValueError("a table requires at least one column")

    def line(cells: Iterable[View[Never]]) -> View[Never]:
        return Grid(*cells, columns=len(fields), min_width=1, gap=gap)

    header = (
        HStack(
            row_prefix(False, False if selected_keys is not None else None),
            line(Text(field.title) for field in fields).expand(),
        )
        .foreground(Palette.secondary)
        .bold()
        .underline()
    )

    def content(item: T) -> View[Never]:
        return line(field.cell(item) for field in fields)

    return VStack(
        header,
        ListView(
            id,
            items,
            key=key,
            content=content,
            on_select=on_select,
            selected_keys=selected_keys,
            empty=empty,
            height=height,
        ),
    )
