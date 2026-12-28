"""Tables with a fixed header and a selectable, vertically scrolling body."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Never

from ..view import Grid, HStack, Text, View, VStack
from .lists import ListView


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
    height: int | None = None,
    gap: int = 1,
) -> View[M]:
    """Divide the width equally. Height limits body rows only."""
    fields = tuple(columns)
    if not fields:
        raise ValueError("a table requires at least one column")

    def line(cells: Iterable[View[Never]]) -> View[Never]:
        return Grid(*cells, columns=len(fields), min_width=1, gap=gap)

    header = HStack(Text("  "), line(Text(field.title) for field in fields).expand()).bold().underline()

    def content(item: T) -> View[Never]:
        return line(field.cell(item) for field in fields)

    return VStack(header, ListView(id, items, key=key, content=content, on_select=on_select, height=height))
