"""Filter and inspect a small UTF-8 CSV file with a header row."""

import argparse
import csv
import sys
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import Enum, auto
from pathlib import Path
from typing import Never, assert_never

from tubame import (
    App,
    Button,
    Checkbox,
    Choice,
    Column,
    Dialog,
    Done,
    FullScreen,
    Inline,
    Key,
    KeyCode,
    ScrollView,
    Select,
    Table,
    Text,
    TextField,
    Transition,
    View,
    VStack,
    ZStack,
    none,
)


@dataclass(frozen=True, slots=True)
class Record:
    number: int
    cells: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Model:
    names: tuple[str, ...]
    rows: tuple[Record, ...]
    query: str = ""
    column: int = 0
    descending: bool = False
    detail: Record | None = None
    offset: int = 0
    scroll: int = 0


@dataclass(frozen=True, slots=True)
class Sort:
    column: int


class Action(Enum):
    REVERSE = auto()
    CLOSE = auto()
    QUIT = auto()
    UP = auto()
    DOWN = auto()
    PREVIOUS = auto()
    NEXT = auto()


type Msg = str | Sort | Record | Action


def update(m: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case str():
            return replace(m, query=msg), none()
        case Sort(index):
            return replace(m, column=index), none()
        case Record():
            return replace(m, detail=msg, offset=0, scroll=0), none()
        case Action.REVERSE:
            return replace(m, descending=not m.descending), none()
        case Action.CLOSE:
            return replace(m, detail=None), none()
        case Action.UP | Action.DOWN:
            offset = m.offset + (1 if msg == Action.DOWN else -1)
            return replace(m, scroll=0, offset=max(0, min(offset, len(m.names) - 1))), none()
        case Action.PREVIOUS | Action.NEXT:
            delta = 4 if msg == Action.NEXT else -4
            return replace(m, scroll=max(0, m.scroll + delta)), none()
        case Action.QUIT:
            return Done(m)
        case _:
            assert_never(msg)


def column(index: int, name: str) -> Column[Record]:
    # Capture a stable column index: projection can request cells repeatedly or out of order.
    def cell(record: Record) -> View[Never]:
        return Text(record.cells[index]).frame(height=1)

    return Column(name, cell)


def view(m: Model) -> View[Msg]:
    query = m.query.casefold()
    matches = sorted(
        (r for r in m.rows if any(query in c.casefold() for c in r.cells)),
        key=lambda r: r.cells[m.column].casefold(),
        reverse=m.descending,
    )
    options = tuple(Choice(str(i), "Sort: " + name, i) for i, name in enumerate(m.names))
    fields = tuple(column(i, name) for i, name in enumerate(m.names))
    table = Table("rows", matches, columns=fields, key=lambda r: str(r.number), on_select=lambda r: r, height=8)
    base = VStack(
        Text(f"CSV  /  {len(matches)} of {len(m.rows)} records").bold(),
        TextField("filter", m.query, label="Find: ", on_change=str),
        Select("column", options, m.column, on_change=Sort),
        Checkbox("reverse", "Descending", m.descending, on_change=lambda _: Action.REVERSE),
        table if matches else Text("No matching records"),
        Text("Tab: move   Enter: open   Esc: quit").dim(),
    ).bind(Key(KeyCode.ESCAPE), Action.QUIT)
    if m.detail is None:
        return base
    content = (
        VStack(
            Text(f"Field {m.offset + 1}/{len(m.names)}: {m.names[m.offset]}").bold(),
            ScrollView(Text(m.detail.cells[m.offset] or "(empty)"), height=5, offset=m.scroll, follow_focus=False),
            Text("Up/Down: fields   PgUp/PgDn: scroll").dim(),
            Button("close", "Close", on_press=Action.CLOSE),
        )
        .bind(Key(KeyCode.UP), Action.UP)
        .bind(Key(KeyCode.DOWN), Action.DOWN)
        .bind(Key(KeyCode.PAGE_UP), Action.PREVIOUS)
        .bind(Key(KeyCode.PAGE_DOWN), Action.NEXT)
    )
    return ZStack(base, Dialog("detail", content, title=f"Record {m.detail.number}", on_dismiss=Action.CLOSE))


def application(lines: Iterable[str]) -> App[Model, Msg]:
    reader = csv.reader(lines, strict=True)
    names = tuple(next(reader, ()))
    if not names or any(not name.strip() or len(name.splitlines()) != 1 for name in names):
        raise ValueError("expected a CSV header with nonempty column names")
    rows: list[Record] = []
    for cells in reader:
        if not cells:
            continue
        if len(cells) != len(names):
            raise ValueError(f"wrong number of fields at line {reader.line_num}")
        rows.append(Record(len(rows) + 1, tuple(cells)))
    return App(initial=Model(names, tuple(rows)), view=view, update=update)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    try:
        with Path(args.file).open(encoding="utf-8-sig", newline="") as stream:
            app = application(stream)
        app.run(FullScreen(mouse=True) if args.full else Inline(keep=False))
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, csv.Error, RuntimeError, EOFError) as exc:
        print(f"csv_viewer: {str(exc)!r}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
